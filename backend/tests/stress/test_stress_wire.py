"""The wire under hostile JSON: ``parse_chat_body`` (the request) and ``project_frame`` (the allow-list every stored
event passes on its way out), BE0 ``agent/wire.py``.

Rules: ST-01 (10x every cap, ratio), ST-03 (totality: only ``ChatRefused`` with ``chat_body`` or ``chat_history``;
closed outputs; bounds; the projector is idempotent), PY-06, SEC-05 (a refusal never echoes input), TEST-05 (the
size bound at cap, cap plus one byte). BE0's own tests hold the named cases; these hold every shape the generator
draws, and the exact byte boundary of a frame.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from phiuto.agent import actions, wire
from phiuto.agent.vocab import CHAT_VOCAB, ChatRefused
from phiuto.knowledge.limits import STEP_LABELS
from tests.stress.fuzz import LINEAR_RATIO_MAX, UNSEEN, Fuzz, cpu_ratio, nested, scaled

ALLOWED_KEYS: dict[str, tuple[frozenset[str], frozenset[str]]] = {   # kind: (always, optional)
    "status": (frozenset({"phase"}), frozenset()),
    "step": (frozenset({"tool", "label", "ok"}), frozenset()),
    "answer": (frozenset({"blocks", "suggestions", "sources", "notices", "lang"}), frozenset({"partial"})),
    "intent": (frozenset({"mode", "steps"}), frozenset()),
    "refusal": (frozenset({"code", "detail"}), frozenset()),
    "limit": (frozenset({"left_today"}), frozenset({"retry_after_s"})),
}
SOURCE_KEYS = frozenset({*wire.SOURCE_STR_KEYS, "stale", "cited"})
_TURN_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")


def _screen(stream: Fuzz) -> Any:
    if stream.rng.random() < 0.2:
        return stream.json_value(3, 5)
    out: dict[str, Any] = {"route": stream.pick(("entry", "run", "other", "RUN", 3, stream.text(10)))}
    for name, keys in wire.SCREEN_KEYS.items():
        if name != "route" and stream.rng.random() < 0.6:
            out[name] = {stream.pick(keys) if stream.rng.random() < 0.8 else stream.key(): stream.scalar()
                         for _ in range(stream.rng.randint(0, 6))}
    return out


def _history(stream: Fuzz) -> Any:
    if stream.rng.random() < 0.15:
        return stream.json_value(3, 10)
    items: list[Any] = []
    for _ in range(stream.rng.randint(0, 10)):
        role = stream.pick(("user", "assistant")) if stream.rng.random() < 0.9 else stream.pick(("system", "", None))
        item: dict[str, Any] = {"role": role, "text": stream.text(40) if stream.rng.random() < 0.9 else stream.text(3_100)}
        if stream.rng.random() < 0.1:
            item[stream.key()] = stream.scalar()
        items.append(item)
    return items


def _body(stream: Fuzz) -> Any:
    """A request body: mostly the eight keys with values near their caps, one in ten a value just outside its rule, and
    sometimes anything at all."""
    if stream.rng.random() < 0.1:
        return stream.json_value(4, 6)
    valid = {
        "message": lambda: stream.text(stream.pick((60, 60, 60, 2_100))) if stream.rng.random() < 0.9 else stream.long_run(2_100),
        "turn_id": lambda: stream.pick(("abcdefgh", "a" * 64, None)), "history": lambda: _history(stream),
        "screen": lambda: _screen(stream),
        "actions": lambda: [stream.pick(sorted(actions.ACTION_IDS)) if stream.rng.random() < 0.7 else stream.text(50)
                            for _ in range(stream.rng.randint(0, 70))],
        "lang": lambda: stream.pick(("", "sv", "en")), "scout": lambda: stream.pick((None, "0" * 32, stream.text(100))),
        "depth": lambda: stream.pick((None, "deep")),
    }
    outside = ("a" * 65, "abc", "SV", "de", "DEEP", 1, stream.text(140), stream.json_value(2, 4))
    body = {k: (make() if stream.rng.random() < 0.9 else stream.pick(outside)) for k, make in valid.items() if stream.rng.random() < 0.5}
    body.setdefault("message", stream.text(80))
    if stream.rng.random() < 0.05:
        body[stream.key()] = stream.scalar()
    return body


def _check_request(stream: Fuzz, i: int, body: Any, req: wire.ChatRequest) -> None:
    stream.check(1 <= len(req.message) <= wire.MESSAGE_MAX and req.message == req.message.strip(), i, body, "message")
    stream.check(not UNSEEN.intersection(map(ord, req.message + "".join(t["text"] for t in req.history))), i, body, "unseen")
    stream.check(req.turn_id is None or bool(_TURN_ID.fullmatch(req.turn_id)), i, body, "turn_id")
    texts = [item["text"] for item in req.history]
    stream.check(len(req.history) <= wire.HISTORY_ITEMS_MAX and all(0 < len(t) <= wire.HISTORY_ITEM_MAX for t in texts)
                 and sum(map(len, texts)) <= wire.HISTORY_TOTAL_MAX, i, body, "history caps")
    stream.check(all(set(item) == {"role", "text"} and item["role"] in ("user", "assistant") for item in req.history), i, body, "roles")
    stream.check(len(set(req.actions)) == len(req.actions) and set(req.actions) <= actions.ACTION_IDS, i, body, "actions")
    stream.check(req.lang in ("", "sv", "en") and req.depth in (None, "deep"), i, body, "hints")
    stream.check(req.scout is None or (isinstance(req.scout, str) and 0 < len(req.scout) <= wire.SCOUT_MAX), i, body, "scout")
    for name, value in req.screen.items():
        if name == "route":
            stream.check(value in wire.SCREEN_KEYS["route"], i, body, "route")
            continue
        stream.check(name in wire.SCREEN_KEYS and set(value) <= set(wire.SCREEN_KEYS[name]), i, body, "screen key")
        for item in value.values():
            ok = isinstance(item, (bool, int)) or (isinstance(item, str) and 0 < len(item) <= wire.SCREEN_STR_MAX
                                                   and not any(m in item for m in ("#", "?", "://"))
                                                   and not UNSEEN.intersection(map(ord, item)))
            stream.check(ok and (not isinstance(item, int) or isinstance(item, bool) or abs(item) <= 10 ** 9), i, body, "screen value")
    (req.message + "".join(texts)).encode("utf-8")                              # strict: no lone surrogate reaches a model


def test_parse_chat_body_is_total_and_everything_it_accepts_is_inside_the_caps() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``_scalar`` without its ``len(text) > SCREEN_STR_MAX`` clause)."""
    stream = Fuzz("parse_chat_body")
    accepted = 0
    for i in range(scaled(1_500)):
        body = _body(stream)
        try:
            req = wire.parse_chat_body(body)
        except ChatRefused as refusal:
            stream.check(refusal.code in ("chat_body", "chat_history") and refusal.detail == CHAT_VOCAB[refusal.code], i, body, "refusal")
            continue
        accepted += 1
        _check_request(stream, i, body, req)
    assert accepted > scaled(1_500) // 5                        # the invariants were exercised, not refused away


@pytest.mark.parametrize("over", [
    {"message": "a" * (10 * wire.MESSAGE_MAX)},
    {"message": "hi", "history": [{"role": "user", "text": "x"}] * (10 * wire.HISTORY_ITEMS_MAX)},
    {"message": "hi", "history": [{"role": "user", "text": "x" * (10 * wire.HISTORY_ITEM_MAX)}]},
    {"message": "hi", "screen": {"board": {"view": "v" * (10 * wire.SCREEN_BYTES_MAX)}}},
    {"message": "hi", "screen": nested(10_000, {})},
    {"message": "hi", "actions": ["leads.filter.set"] * (10 * wire.ACTIONS_MAX)},
    {"message": "hi", "scout": "s" * (10 * wire.SCOUT_MAX)},
], ids=["message", "history-items", "history-item", "screen-bytes", "screen-depth", "actions", "scout"])
def test_ten_times_each_cap_is_refused_with_a_fixed_sentence(over: dict[str, Any]) -> None:
    with pytest.raises(ChatRefused) as caught:
        wire.parse_chat_body(over)
    assert caught.value.code in ("chat_body", "chat_history") and str(caught.value) == caught.value.code


def test_parsing_cost_is_linear_in_the_message_and_in_the_screen() -> None:
    assert cpu_ratio(_parse_quietly, lambda n: {"message": "ab. " * n}, 2_000) < LINEAR_RATIO_MAX
    assert cpu_ratio(_parse_quietly, lambda n: {"message": "hi", "screen": {"board": {"view": "v" * n}}}, 20_000) < LINEAR_RATIO_MAX


def _parse_quietly(body: Any) -> None:
    try:
        wire.parse_chat_body(body)
    except ChatRefused:
        pass                                                     # a refusal is an answer: its cost is what is measured


def _valid_frames() -> list[dict[str, Any]]:
    claim = {"text": "Ask about timing.", "status": "inferred", "source_ids": ["s1"], "quote": "about timing"}
    row = {"id": "s1", "host": "h.example.invalid", "url": "https://h.example.invalid/a", "title": "T", "publisher": "P", "tier": "B",
           "cls": "official", "access": "read", "fetched_at": "2026-10-06", "published": "", "stale": False, "cited": True}
    answer = wire.answer_frame({"blocks": [{"text": "Ask about timing.", "claims": [claim]}], "suggestions": ["Next?"],
                                "sources": [row], "notices": ["ai_draft"], "lang": "en", "partial": True})
    steps = [{"action_id": "leads.filter.set", "args": {"search": "Acme"}, "tier": "T1"}]
    return [wire.status_frame("working"), wire.step_frame("read_source", "Reading a source", True), answer,
            wire.intent_frame("guide", steps), wire.refusal_frame("chat_person"), wire.limit_frame(3, 60)]


def _mutate(stream: Fuzz, frame: dict[str, Any]) -> dict[str, Any]:
    """One frame with one to three slots replaced, removed or added, at any depth, and a hostile ``seq``."""
    event: dict[str, Any] = json.loads(json.dumps(frame))
    for _ in range(stream.rng.randint(1, 3)):
        node: Any = event
        for _ in range(stream.rng.randint(0, 3)):
            inner = [v for v in (node.values() if isinstance(node, dict) else node) if isinstance(v, (dict, list)) and v]
            if not inner:
                break
            node = stream.pick(inner)
        if isinstance(node, dict) and node:
            roll, key = stream.rng.random(), stream.pick(sorted(node))
            if roll < 0.3:
                node.pop(key)
            elif roll < 0.8:
                node[key] = stream.json_value(2, 4)
            else:
                node[stream.key()] = stream.json_value(1, 3)
        elif isinstance(node, list) and node:
            node[stream.rng.randrange(len(node))] = stream.json_value(2, 4)
    event["seq"] = stream.pick((1, 7, 0, -1, True, 2 ** 63, "1", None)) if stream.rng.random() < 0.3 else 1 + stream.rng.randrange(10 ** 6)
    return event


def test_project_frame_is_total_closed_bounded_and_idempotent() -> None:
    stream = Fuzz("project_frame")
    frames, shown_count = _valid_frames(), 0
    for i in range(scaled(4_000)):
        event = _mutate(stream, stream.pick(frames))
        shown = wire.project_frame(event)
        if shown is None:
            continue
        shown_count += 1
        kind = shown["kind"]
        always, optional = ALLOWED_KEYS[kind]
        stream.check(always <= set(shown) - {"seq", "kind"} <= always | optional, i, event, "keys outside the allow-list")
        stream.check(type(shown["seq"]) is int and shown["seq"] >= 1, i, event, "seq")
        stream.check(wire.frame_size(shown) <= wire.FRAME_BYTES_MAX, i, event, "over the size bound")
        stream.check(wire.project_frame(shown) == shown, i, event, "not idempotent")
        if kind == "refusal":
            stream.check(shown["detail"] == CHAT_VOCAB[shown["code"]], i, event, "a refusal sentence of its own")
        if kind == "answer":
            stream.check(all(set(r) == SOURCE_KEYS for r in shown["sources"]) and set(shown["notices"]) <= set(wire.NOTICES), i, event, "answer")
    assert shown_count > scaled(4_000) // 10


def _answer_of_size(target: int, char: str = "x") -> dict[str, Any]:
    """An answer event whose projected frame is exactly ``target`` bytes: six blocks of 3,000 bytes of ``char`` (one
    byte or two), and a seventh cut to fit and padded with one-byte characters."""
    width = len(char.encode("utf-8"))
    blocks = [{"text": char * (3_000 // width), "claims": []} for _ in range(6)] + [{"text": "", "claims": []}]
    event = {"seq": 1, **wire.answer_frame({"blocks": blocks, "suggestions": [], "sources": [], "notices": [], "lang": "en"})}
    need = target - wire.frame_size(event)
    assert 0 <= need <= width * 8_000, need
    blocks[-1]["text"] = char * (need // width) + "x" * (need % width)
    return event


@pytest.mark.parametrize("char", ["x", "\U000000e9"], ids=["ascii", "two-byte"])
def test_a_frame_of_exactly_the_size_bound_is_sent_and_one_byte_more_is_not(char: str) -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``<= FRAME_BYTES_MAX`` read as ``<= FRAME_BYTES_MAX + 1`` in ``project_frame``)."""
    at_cap = _answer_of_size(wire.FRAME_BYTES_MAX, char)
    assert wire.frame_size(wire.project_frame(at_cap)) == wire.FRAME_BYTES_MAX
    assert wire.project_frame(_answer_of_size(wire.FRAME_BYTES_MAX + 1, char)) is None


# Fixed finding X2-01: a string where the allow-list wants a list is refused, never split into characters.
@pytest.mark.parametrize("field", ["suggestions", "source_ids", "notices", "blocks"])
def test_a_string_where_a_list_belongs_is_refused_not_split_into_characters(field: str) -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``_items`` accepts a ``str`` as a list, finding X2-01)."""
    claim = {"text": "x", "status": "stated", "source_ids": "s1" if field == "source_ids" else ["s1"]}
    event = {"seq": 1, "kind": "answer", "blocks": [{"text": "x", "claims": [claim]}], "notices": [], "lang": "en", "sources": [],
             "suggestions": []}
    if field != "source_ids":
        event[field] = "ai_draft" if field == "notices" else "hello"
    assert wire.project_frame(event) is None


# Fixed finding X2-02 and SQ2: every closed field of an intent step and a step frame is checked against its closed list.
STEP_OK = {"seq": 1, **wire.step_frame("read_source", STEP_LABELS["read_source"], True)}
INTENT_OK = {"seq": 1, **wire.intent_frame("guide", [{"action_id": "leads.filter.set", "args": {"search": "Acme"}, "tier": "T1"}])}


@pytest.mark.parametrize(("event", "why"), [
    ({**INTENT_OK, "steps": [{**INTENT_OK["steps"][0], "action_id": "scout.delete.everything"}]}, "an action id outside the table"),
    ({**INTENT_OK, "steps": [{**INTENT_OK["steps"][0], "tier": "T3"}]}, "a tier the table does not give that id"),
    ({**STEP_OK, "tool": "run_shell"}, "a tool outside TOOL_NAMES"),
    ({**STEP_OK, "label": "Reading your e-mail"}, "a label that is not the tool's own sentence"),
], ids=["action-id", "tier", "tool", "label"])
def test_a_closed_field_of_a_step_outside_its_closed_list_is_refused(event: dict[str, Any], why: str) -> None:
    """Seen red 2026-10-09 (scratch copy; mutants: ``_intent`` reads the tier against ``TIERS``; ``_step`` reads the label as any short string)."""
    assert wire.project_frame(STEP_OK) is not None and wire.project_frame(INTENT_OK) is not None
    assert actions.load_table()["leads.filter.set"]["tier"] == "T1"
    assert wire.project_frame(event) is None, why


HEX = "0123456789abcdef"


def _near_misses(stream: Fuzz) -> list[str]:
    """Scouts that are one edit away from exactly 32 lowercase hex characters."""
    good = "".join(stream.pick(HEX) for _ in range(32))
    at = stream.rng.randrange(32)
    return [good[:31], good + stream.pick(HEX), good.upper(), good[:at] + stream.pick("gGzZ-_ .") + good[at + 1:],
            good[:at] + "\x00" + good[at + 1:], good + "\n", "\n" + good, good[:at] + "\u0661" + good[at + 1:], good + "\u200b"]


def test_a_scout_is_exactly_thirty_two_lowercase_hex_characters_or_the_body_is_refused() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``_SCOUT`` accepts any one to 32 characters)."""
    stream = Fuzz("scout")
    for i in range(scaled(200)):
        good = "".join(stream.pick(HEX) for _ in range(32))
        stream.check(wire.parse_chat_body({"message": "hi", "scout": good}).scout == good, i, good, "a good scout refused")
        for bad in _near_misses(stream):
            if bad == good:
                continue
            with pytest.raises(ChatRefused) as caught:
                wire.parse_chat_body({"message": "hi", "scout": bad})
            stream.check(caught.value.code == "chat_body", i, bad, "wrong refusal")


def test_a_screen_string_holding_a_thirty_two_hex_token_is_dropped_not_kept() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``_scalar`` without its ``_HEX32`` test). The digest is the only place the wire
    reads free strings from the visitor; ``project_frame`` reads closed lists only."""
    stream = Fuzz("screen_hex")
    for i in range(scaled(200)):
        token = "".join(stream.pick(HEX + HEX.upper()) for _ in range(32))
        value = stream.pick(("", "x ", "see ")) + token + stream.pick(("", " y", ".", " z"))
        screen = wire.parse_chat_body({"message": "hi", "screen": {"board": {"view": value}}}).screen
        stream.check(token not in str(screen), i, value, "a share token survived in the digest")


@pytest.mark.parametrize("url", ["http://h.example.invalid/a", "javascript:alert(1)", "data:text/html,x", "//h.example.invalid/a",
                                 "ftp://h.example.invalid/a", "HTTPS://h.example.invalid/a", " https://h.example.invalid/a",
                                 "https://h.example.invalid/a b", "https://h.example.invalid/\u00e9", "h.example.invalid/a"])
def test_a_source_url_that_is_not_a_plain_lowercase_https_address_refuses_the_frame(url: str) -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``_url`` without its ``startswith("https://")`` test). Live: the whole frame is
    skipped (``None``), not just the row, and an upper-case scheme is refused too."""
    good = {"seq": 1, **_valid_frames()[2]}
    assert wire.project_frame(good) is not None
    bad = json.loads(json.dumps(good))
    bad["sources"][0]["url"] = url
    assert wire.project_frame(bad) is None
    bad["sources"][0]["url"] = ""
    assert wire.project_frame(bad) is not None                  # "" is a source with no link
