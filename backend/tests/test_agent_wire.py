"""The wire contract: the request body, and the frame allow-list (backend spec section 3; threat rows T14 and T15, and the "raw
debug event never reaches the wire" row). The vocabulary itself is pinned in ``test_agent_vocab.py``.

Mutations, each applied to a private scratch copy of the package (never the repo file), the named test seen red, the copy
restored (cmp-identical to the repo file) and seen green:
* seen red 2026-10-08 (scratch copy): M7.1 ``ChatRefused.detail`` built from anything but the vocabulary (vocab.py)  -> test_no_sentence_echoes_input_and_each_is_strict_clean
* seen red 2026-10-08 (scratch copy): M7.2 ``project_frame`` returning an unknown kind with all its fields  -> test_a_raw_debug_event_never_reaches_the_wire
* seen red 2026-10-08 (scratch copy): M7.3 the ``source`` projector copying the whole row  -> test_an_answer_frame_is_rebuilt_key_by_key_from_the_allow_list
* seen red 2026-10-08 (scratch copy): M7.4 ``i in actions.ACTION_IDS`` removed from the id filter  -> test_actions_the_server_does_not_know_are_dropped_silently
* seen red 2026-10-08 (scratch copy): M7.5 the ``#``, ``?`` and ``://`` test removed from ``_scalar``  -> test_the_screen_keeps_only_the_listed_slices_keys_and_scalars
* seen red 2026-10-08 (scratch copy): M7.6 the ``HISTORY_TOTAL_MAX`` check removed  -> test_the_history_caps_are_chat_history
* seen red 2026-10-08 (scratch copy): M7.7 ``MESSAGE_MAX + 1``  -> test_the_message_cap_is_exact_and_its_sentence_tells_the_visitor_to_shorten
* seen red 2026-10-08 (scratch copy): M7.8 a request prints its text again  -> test_a_request_prints_no_text_no_history_no_digest_and_no_token
* seen red 2026-10-08 (scratch copy): M7.9 a lone surrogate counted by the plain encoder  -> test_the_wire_is_total_on_a_lone_surrogate_in_the_screen
* seen red 2026-10-08 (scratch copy): M7.10 ``SOURCE_STR_MAX`` raised to 6000  -> test_the_projector_cuts_lists_at_their_caps_and_refuses_strings_past_theirs
* seen red 2026-10-08 (scratch copy): M7.11 the claim slice of the projector removed  -> test_the_projector_cuts_lists_at_their_caps_and_refuses_strings_past_theirs
* seen red 2026-10-08 (scratch copy): M7.12 an event over the frame size passes  -> test_a_frame_over_the_size_bound_is_not_sent
* seen red 2026-10-08 (scratch copy): M7.13 a static answer frame loses its source  -> test_the_names_the_parity_task_asserts_exist_and_a_static_answer_frame_passes_unchanged
* seen red 2026-10-08 (scratch copy): M7.14 a string accepted as a list  -> test_a_string_where_a_list_belongs_drops_the_frame_instead_of_splitting_it_into_characters
* seen red 2026-10-08 (scratch copy): M7.15 a step label checked against every tool's sentence  -> test_a_step_and_an_intent_frame_stay_inside_their_closed_lists
* seen red 2026-10-08 (scratch copy): M7.16 an intent step's tier checked against the four tiers only  -> test_a_step_and_an_intent_frame_stay_inside_their_closed_lists
* seen red 2026-10-08 (scratch copy): M7.17 the all-strings check of ``actions`` removed  -> test_a_value_that_is_not_a_string_never_reaches_the_intent_check
* seen red 2026-10-08 (scratch copy): M7.18 the ``isinstance(args, dict)`` check of an intent step removed  -> test_a_value_that_is_not_a_string_never_reaches_the_intent_check
* seen red 2026-10-08 (scratch copy): M7.19 a fifth notice added to ``wire.NOTICES`` only (superseded by R1.20: NOTICES is now imported)
Fix round 1 (M7.1-M7.18 re-run on the fixed module, M7.3 and M7.9 on their new anchors, all seen red again 2026-10-08):
* seen red 2026-10-08 (scratch copy): R1.1 ``SOURCE_ID_MAX = 40``  -> test_a_source_id_is_as_long_as_the_knowledge_core_allows_and_no_longer
* seen red 2026-10-08 (scratch copy): R1.2 a claim's source ids capped at 40 again  -> test_a_source_id_is_as_long_as_the_knowledge_core_allows_and_no_longer
* seen red 2026-10-08 (scratch copy): R1.3 a source tier as free text  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.4 a source cls as free text  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.5 a source access as free text  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.6 a source url as free text  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.7 fetched_at as free text  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.8 published as free text  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.9 ``bool(raw["stale"])``  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.10 ``bool(raw["cited"])``  -> test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date
* seen red 2026-10-08 (scratch copy): R1.11 a link checked for its https prefix only  -> test_the_projector_keeps_a_link_or_a_date_exactly_when_the_knowledge_core_does
* seen red 2026-10-08 (scratch copy): R1.12 a step's ``ok`` passed through raw  -> test_a_step_frame_carries_a_real_boolean
* seen red 2026-10-08 (scratch copy): R1.13 the ``ARGS_JSON_MAX`` check removed from ``_intent``  -> test_an_intent_steps_args_are_cut_at_the_tables_byte_cap_for_a_known_id
* seen red 2026-10-08 (scratch copy): R1.14 an intent's mode passed through raw  -> test_an_intents_mode_is_guide_or_act_and_nothing_else
* seen red 2026-10-08 (scratch copy): R1.15 ``partial`` kept when truthy  -> test_partial_is_shown_only_when_it_is_true
* seen red 2026-10-08 (scratch copy): R1.16 the screen integer's lower bound removed  -> test_a_screen_integer_is_kept_down_to_its_lower_bound_and_not_past_it
* seen red 2026-10-08 (scratch copy): R1.17 the suggestion cap raised to 30000  -> test_a_suggestion_is_cut_at_its_cap
* seen red 2026-10-08 (scratch copy): R1.18 ``allow_nan=False`` removed from ``frame_size``  -> test_a_nan_or_an_infinity_never_reaches_the_wire
* seen red 2026-10-08 (scratch copy): R1.19 the scout checked by length only  -> test_the_scout_is_a_share_token_or_nothing
* seen red 2026-10-08 (scratch copy): R1.20 ``NOTICES`` re-defined as a literal copy in wire  -> test_the_notices_and_the_claim_statuses_are_the_knowledge_cores_own
BE0 lane fix round:
* seen red 2026-10-08 (scratch copy): L3 ``SCOUT_MAX = 33``  -> test_the_scout_length_is_a_named_constant_the_stress_plan_reads
"""

from __future__ import annotations

import json

import pytest

from phiuto import publicview
from phiuto.agent import actions, hygiene, wire
from phiuto.agent.vocab import CHAT_VOCAB, ChatRefused
from phiuto.knowledge import claims, sources
from tests.agent_fixtures import load_corpus
from tests.test_agent_vocab import WORDS

CORPUS = load_corpus()


def refused(body, code):
    with pytest.raises(ChatRefused) as caught:
        wire.parse_chat_body(body)
    assert caught.value.code == code and caught.value.detail == CHAT_VOCAB[code]
    return caught.value


def test_no_sentence_echoes_input_and_each_is_strict_clean():
    for code, sentence in CHAT_VOCAB.items():
        assert publicview.STRICT.search(sentence) is None and WORDS.search(sentence) is None, code
    hostile = ["Bearer " + "q" * 30, CORPUS["email"], "x" * 3000, CORPUS["injection"]]
    for text in hostile:
        for body in ({"message": text, "history": [{"role": "user", "text": text}] * 9}, {"message": text, "lang": text},
                     {"message": text, text: 1}):
            try:
                wire.parse_chat_body(body)
            except ChatRefused as exc:
                assert text[:20] not in exc.detail and text[:20] not in str(exc) and exc.detail == CHAT_VOCAB[exc.code]
    with pytest.raises(ChatRefused) as caught:
        hygiene.clean_text(CORPUS["key-shape"])
    assert CORPUS["key-shape"][5:25] not in caught.value.detail


def test_a_minimal_and_a_full_body_parse():
    assert wire.parse_chat_body({"message": "  What fits?  "}) == wire.ChatRequest("What fits?")
    full = wire.parse_chat_body({
        "message": "Filter to fit 80", "turn_id": "turn_0123456789", "history": [{"role": "user", "text": "hi"}],
        "screen": {"route": "run", "board": {"view": "table", "shown": 12}}, "actions": ["leads.filter.set", "nope.not.real"],
        "lang": "sv", "scout": "a" * 32, "depth": "deep"})
    assert (full.turn_id, full.lang, full.scout, full.depth) == ("turn_0123456789", "sv", "a" * 32, "deep")
    assert full.history == ({"role": "user", "text": "hi"},) and full.actions == ("leads.filter.set",)
    assert full.screen == {"route": "run", "board": {"view": "table", "shown": 12}}


@pytest.mark.parametrize("body", [
    [], "x", None, {}, {"message": 5}, {"message": ""}, {"message": " \U0000200b "}, {"message": "a" * 2001}, {"message": "hi", "typo": 1},
    {"message": "hi", "turn_id": "short"}, {"message": "hi", "turn_id": "bad id with spaces"}, {"message": "hi", "turn_id": 7},
    {"message": "hi", "lang": "fr"}, {"message": "hi", "lang": None}, {"message": "hi", "depth": "fast"}, {"message": "hi", "scout": 5},
    {"message": "hi", "scout": "a" * 129}, {"message": "hi", "actions": "leads.open"}, {"message": "hi", "actions": [1]},
    {"message": "hi", "actions": ["a.b"] * 65}, {"message": "hi", "screen": []}, {"message": "hi", "screen": {"x": "y" * 5000}}])
def test_a_malformed_body_is_chat_body(body):
    refused(body, "chat_body")


def test_the_message_cap_is_exact_and_its_sentence_tells_the_visitor_to_shorten():
    assert wire.parse_chat_body({"message": "a" * 2000}).message == "a" * 2000
    assert wire.parse_chat_body({"message": "a" * 2000 + "\U0000200b" * 50}).message == "a" * 2000      # the cap is read after cleaning
    assert "shorten" in refused({"message": "a" * 2001}, "chat_body").detail


def test_the_history_caps_are_chat_history():
    assert wire.MESSAGE_MAX + wire.HISTORY_TOTAL_MAX == hygiene.INPUT_TOTAL_MAX == 14_000
    ok = [{"role": "user", "text": "x" * 3000}] * 4
    assert len(wire.parse_chat_body({"message": "hi", "history": ok}).history) == 4
    for history in ([{"role": "user", "text": "x"}] * 9, ok + [{"role": "user", "text": "x"}], [{"role": "user", "text": "x" * 3001}],
                    [{"role": "system", "text": "x"}], [{"role": "user"}], [{"role": "user", "text": "x", "extra": 1}], ["x"], "x",
                    [{"role": "user", "text": " "}], [{"role": "assistant", "text": 5}]):
        refused({"message": "hi", "history": history}, "chat_history")
    refused({"message": "hi", "history": [{"role": "user", "text": "y" * 3000}] * 4 + [{"role": "user", "text": "z" * 10}]},
            "chat_history")


def test_actions_the_server_does_not_know_are_dropped_silently():
    body = {"message": "hi", "actions": ["leads.open", "LEADS.OPEN", "leads.open", "x" * 60, "a.b.c", "", "scout.delete"]}
    assert wire.parse_chat_body(body).actions == ("leads.open", "scout.delete")        # known, in order, once; a newer client is no 400


def test_the_screen_keeps_only_the_listed_slices_keys_and_scalars():
    shaped, pasted = "0123456789abcdef" * 2, "see https://x.example.invalid/a?b=1#c"
    raw = {"route": "entry", "entry": {"step": "typing", "website_filled": True, "readback": shaped, "blocked": pasted, "extra": "x"},
           "run": {"phase": "live", "leads_total": 12, "stage": ["a"], "retrying": None},
           "board": {"selected_lead": "L-1", "view": "a" * 41, "shown": 3.5, "fit80": False}, "ui": {"nav_open": False},
           "sources": "lane", "location": {"href": "https://x.example.invalid/"}, "secret": {"a": "b"}}
    assert wire.clean_screen(raw) == {"route": "entry", "entry": {"step": "typing", "website_filled": True},
                                      "run": {"phase": "live", "leads_total": 12}, "board": {"selected_lead": "L-1", "fit80": False},
                                      "ui": {"nav_open": False}}
    assert wire.clean_screen({"route": "elsewhere"}) == {} and wire.clean_screen({"entry": {"step": "a\U0000202eb#c"}}) == {}
    assert wire.clean_screen({"entry": {"step": "a\U0000200bb"}}) == {"entry": {"step": "ab"}}
    for needle in ("#", "?", "://"):
        assert wire.clean_screen({"entry": {"step": f"a{needle}b"}}) == {}


def test_the_screen_keys_are_the_frontends_digest_shape():
    assert wire.SCREEN_KEYS == {
        "route": ("entry", "run", "other"), "entry": ("step", "website_filled", "readback", "blocked"),
        "run": ("phase", "stage", "leads_total", "retrying"),
        "board": ("view", "shown", "total", "fit80", "timing", "phone", "disposition", "has_search", "paused", "selected_lead"),
        "sources": ("lane", "outcome", "has_filter_text"), "ui": ("drawer_open", "nav_open")}


def test_a_raw_debug_event_never_reaches_the_wire():
    for event in ({"seq": 1, "kind": "debug", "message": "x", "data": {"token": "t"}}, {"seq": 1, "kind": "stage", "message": "x"},
                  {"kind": "status", "phase": "working"}, {"seq": 0, "kind": "status", "phase": "working"},
                  {"seq": True, "kind": "status", "phase": "working"}, {"seq": 1, "kind": ["status"]}, None, "x", []):
        assert wire.project_frame(event) is None
    assert wire.project_frame({"seq": 3, "kind": "status", "phase": "writing", "token": "t", "debug": 1}) == {
        "seq": 3, "kind": "status", "phase": "writing"}
    assert wire.project_frame({"seq": 3, "kind": "status", "phase": "thinking"}) is None            # outside the closed list


def test_a_frame_over_the_size_bound_is_not_sent():
    big = wire.answer_frame({"blocks": [{"text": "x" * 8000, "claims": []}] * 4, "suggestions": [], "sources": [], "notices": [],
                             "lang": "en"})
    assert wire.project_frame({"seq": 1, **big}) is None


ANSWER = {"kind": "answer", "seq": 5, "lang": "en", "notices": ["ai_draft"], "suggestions": ["Ask about timing"], "partial": True,
          "blocks": [{"text": "Hello.", "claims": [{"text": "Hello.", "status": "stated", "source_ids": ["s1"], "quote": "q",
                                                    "reason": "x"}], "debug": 1}],
          "sources": [{"id": "s1", "host": "h.example.invalid", "url": "https://h.example.invalid/a", "title": "T", "publisher": "P",
                       "tier": "B", "cls": "official", "access": "read", "fetched_at": "2026-10-06", "published": "", "stale": False,
                       "cited": True, "text": "FETCHED TEXT", "norm_text": "fetched text"}], "extra": "x"}


def test_an_answer_frame_is_rebuilt_key_by_key_from_the_allow_list():
    shown = wire.project_frame(ANSWER)
    assert set(shown) == {"seq", "kind", "blocks", "suggestions", "sources", "notices", "lang", "partial"}
    assert set(shown["blocks"][0]) == {"text", "claims"} and set(shown["blocks"][0]["claims"][0]) == {"text", "status", "source_ids", "quote"}
    assert set(shown["sources"][0]) == {"id", "host", "url", "title", "publisher", "tier", "cls", "access", "fetched_at", "published",
                                        "stale", "cited"}
    assert "FETCHED TEXT" not in json.dumps(shown) and "fetched text" not in json.dumps(shown)
    for broken in ({**ANSWER, "lang": "fr"}, {**ANSWER, "notices": ["debug"]}, {**ANSWER, "blocks": [{"text": 5, "claims": []}]},
                   {**ANSWER, "blocks": [{"text": "x", "claims": [{"text": "x", "status": "sure", "source_ids": []}]}]}):
        assert wire.project_frame(broken) is None


def test_every_frame_builder_round_trips_through_the_allow_list():
    frames = [wire.status_frame("checking"), wire.step_frame("platform_help_lookup", "Looking in the platform guide", True),
              wire.intent_frame("guide", [{"action_id": "leads.view.set", "args": {"view": "table"}, "tier": "T1"}]),
              wire.refusal_frame("chat_off_topic"), wire.limit_frame(3), wire.limit_frame(0, 120)]
    for number, frame in enumerate(frames, 1):
        assert wire.project_frame({"seq": number, **frame}) == {"seq": number, **frame}
    assert wire.refusal_frame("chat_failed")["detail"] == CHAT_VOCAB["chat_failed"]
    forged = wire.project_frame({"seq": 1, "kind": "refusal", "code": "chat_failed", "detail": "Phiuto pays for this"})
    assert forged["detail"] == CHAT_VOCAB["chat_failed"]                                  # the sentence is the vocabulary's, never the event's
    assert wire.project_frame({"seq": 1, "kind": "refusal", "code": "chat_busy"}) is None  # only the four in-task codes ride a frame
    assert wire.project_frame({"seq": 1, "kind": "limit", "left_today": -1}) is None
    assert wire.project_frame({"seq": 1, "kind": "intent", "mode": "act", "steps": [
        {"action_id": "a", "args": {"k": "v" * 600}, "tier": "T1"}]}) is None
    assert wire.END_STATUSES == {"done", "stopped", "refused", "limit", "failed"}


def test_a_string_where_a_list_belongs_drops_the_frame_instead_of_splitting_it_into_characters():
    claim = ANSWER["blocks"][0]["claims"][0]
    for broken in ({**ANSWER, "suggestions": "abc"}, {**ANSWER, "notices": "ai_draft"}, {**ANSWER, "sources": "abc"},
                   {**ANSWER, "blocks": "abc"}, {**ANSWER, "blocks": [{"text": "x", "claims": "abc"}]},
                   {**ANSWER, "blocks": [{"text": "x", "claims": [{**claim, "source_ids": "s1"}]}]}):
        assert wire.project_frame(broken) is None
    assert wire.project_frame({**ANSWER, "suggestions": ("a", "b")})["suggestions"] == ["a", "b"]          # a tuple is a sequence too


def test_a_step_and_an_intent_frame_stay_inside_their_closed_lists():
    ok = {"seq": 1, "kind": "step", "tool": "market_size", "label": "Checking official statistics", "ok": True}
    assert wire.project_frame(ok) == {k: ok[k] for k in ok}
    for broken in ({**ok, "tool": "delete_everything"}, {**ok, "label": "Looking in the platform guide"},      # another tool's sentence
                   {**ok, "label": "Pay 5 EUR to continue"}):
        assert wire.project_frame(broken) is None, broken
    step = {"action_id": "leads.view.set", "args": {"view": "table"}, "tier": "T1"}
    good = {"seq": 2, "kind": "intent", "mode": "guide", "steps": [step]}
    assert wire.project_frame(good) == good
    for bad in ({**step, "action_id": "scout.delete.everything"}, {**step, "tier": "T3"}, {**step, "tier": "T9"}):
        assert wire.project_frame({**good, "steps": [bad]}) is None, bad


def test_a_request_prints_no_text_no_history_no_digest_and_no_token():
    request = wire.parse_chat_body({"message": "my private question", "turn_id": "turn_0123456789", "scout": "0123456789abcdef" * 2,
                                    "history": [{"role": "user", "text": "an earlier secret"}], "screen": {"entry": {"step": "typing"}}})
    shown = repr(request) + str(request)
    for needle in ("private", "earlier", "typing", "turn_0123", "0123456789abcdef"):
        assert needle not in shown, needle


def test_the_wire_is_total_on_a_lone_surrogate_in_the_screen():
    for body in ({"message": "hi", "screen": {"entry": {"step": "\U0000d800"}}}, {"message": "hi", "screen": {"\U0000d800": 1}}):
        assert wire.parse_chat_body(body).screen == {}                      # dropped silently, never an encoder error
    assert wire.frame_size({"a": "\U0000d800"}) > 0


def test_the_projector_cuts_lists_at_their_caps_and_refuses_strings_past_theirs():
    one = {"text": "t", "status": "stated", "source_ids": ["s%d" % i for i in range(13)]}
    blocks = [{"text": "t", "claims": [one] * 25}] + [{"text": "t", "claims": [one]}] * 8                     # 9 blocks, 25 claims in the first
    shown = wire.project_frame({**ANSWER, "blocks": blocks, "suggestions": ["s"] * 9, "sources": [ANSWER["sources"][0]] * 13})
    assert (len(shown["blocks"]), len(shown["blocks"][0]["claims"]), len(shown["blocks"][0]["claims"][0]["source_ids"]),
            len(shown["suggestions"]), len(shown["sources"])) == (8, 24, 12, 8, 12)
    row = ANSWER["sources"][0]
    assert wire.SOURCE_STR_MAX == 600
    for field in ("title", "url", "host"):
        lead = "https://" if field == "url" else ""                                   # a link is a plain https address (fix round 1)
        assert wire.project_frame({**ANSWER, "sources": [{**row, field: lead + "x" * (600 - len(lead))}]}) is not None, field
        assert wire.project_frame({**ANSWER, "sources": [{**row, field: lead + "x" * (601 - len(lead))}]}) is None, field
    block, claim = ANSWER["blocks"][0], ANSWER["blocks"][0]["claims"][0]
    assert wire.project_frame({**ANSWER, "blocks": [{**block, "text": "x" * 8000}]}) is not None
    assert wire.project_frame({**ANSWER, "blocks": [{**block, "text": "x" * 8001}]}) is None
    assert wire.project_frame({**ANSWER, "blocks": [{**block, "claims": [{**claim, "quote": "q" * 400}]}]}) is not None
    assert wire.project_frame({**ANSWER, "blocks": [{**block, "claims": [{**claim, "quote": "q" * 401}]}]}) is None
    assert wire.project_frame({"seq": 1, "kind": "step", "tool": "t" * 65, "label": "l", "ok": True}) is None
    assert wire.project_frame({"seq": 1, "kind": "step", "tool": "t", "label": "l" * 161, "ok": True}) is None
    assert wire.project_frame({"seq": 1, "kind": "limit", "left_today": 1, "retry_after_s": -1}) is None
    assert wire.clean_screen({"board": {"shown": 10 ** 9 + 1}}) == {} and wire.clean_screen({"board": {"shown": 10 ** 9}}) != {}
    assert wire.parse_chat_body({"message": "hi", "turn_id": "a" * 64}).turn_id
    refused({"message": "hi", "turn_id": "a" * 65}, "chat_body")


def test_the_names_the_parity_task_asserts_exist_and_a_static_answer_frame_passes_unchanged():
    """X1 freezes these names; a knowledge ``StaticAnswer.to_wire()`` frame (one authored block, an ``own`` source) is read as it is."""
    for name in ("MESSAGE_MAX", "HISTORY_ITEMS_MAX", "HISTORY_ITEM_MAX", "HISTORY_TOTAL_MAX", "SCREEN_BYTES_MAX", "ACTIONS_MAX", "PHASES",
                 "STATUSES", "NOTICES", "TIERS", "BODY_KEYS", "END_STATUSES", "WIRE_VERSION"):
        assert hasattr(wire, name), name
    static = {"kind": "answer", "seq": 1, "blocks": [{"text": "Phiuto covers the cost of a scout. You do not need an account.", "claims": [
        {"text": "Phiuto covers the cost of a scout.", "status": "stated", "source_ids": ["own:who_pays"]},
        {"text": "You do not need an account.", "status": "stated", "source_ids": ["own:who_pays"]}]}],
        "suggestions": [], "sources": [{"id": "own:who_pays", "host": "", "url": "", "title": "Who pays", "publisher": "Phiuto", "tier": "own",
                                        "cls": "own", "access": "own", "fetched_at": "2026-10-06", "published": "", "stale": False, "cited": True}],
        "notices": [], "lang": "en"}
    assert wire.project_frame(static) == static


def test_a_value_that_is_not_a_string_never_reaches_the_intent_check():
    """``actions.validate_intent`` is not total on a non-string action id or ``args_json`` (BE0 Task 6 review note). The client
    ids it receives are ``ChatRequest.actions``: a body whose ``actions`` holds anything but strings is a ``chat_body`` before any
    id is matched, and the intent frame it builds passes the projector again, where a non-string id or non-object args drop it."""
    for bad in (None, b"leads.open", 5, 1.5, True, ["leads.open"], {"leads.open": 1}):
        refused({"message": "hi", "actions": ["leads.open", bad]}, "chat_body")
    request = wire.parse_chat_body({"message": "hi", "actions": ["leads.open", "scout.delete"]})
    assert request.actions == ("leads.open", "scout.delete") and all(type(i) is str for i in request.actions)
    step = {"action_id": "leads.view.set", "args": {"view": "table"}, "tier": "T1"}
    for bad in ({**step, "action_id": None}, {**step, "action_id": b"leads.view.set"}, {**step, "action_id": ["leads.view.set"]},
                {**step, "action_id": 5}, {**step, "args": None}, {**step, "args": b"{}"}, {**step, "args": '{"view": "table"}'},
                {**step, "tier": None}, {"args": {"view": "table"}, "tier": "T1"}):
        assert wire.project_frame({"seq": 1, "kind": "intent", "mode": "guide", "steps": [bad]}) is None, bad


def test_the_notices_and_the_claim_statuses_are_the_knowledge_cores_own():
    """``wire.NOTICES`` and ``wire.STATUSES`` (names X1 asserts) are the knowledge core's own tuples, not a second copy (PY-18)."""
    assert wire.NOTICES is sources.NOTICES and wire.STATUSES is claims.STATUSES
    assert len(set(wire.NOTICES)) == len(wire.NOTICES) == 4 and set(wire.STATUSES) == {"stated", "inferred", "unknown"}


def _k0a_row(**fields):
    """The ``sources[]`` row the knowledge core itself builds for a registry page (``SourceTable.wire_sources``)."""
    table = sources.SourceTable()
    table.add(sources.Source(**{"id": "s1", "kind": "page", "tier": "A", "cls": "official", "access": "read", **fields}))
    return table.wire_sources()[0]


def _answer_citing(source_id):
    claim = {"text": "Hello.", "status": "stated", "source_ids": [source_id]}
    return {**ANSWER, "blocks": [{"text": "Hello.", "claims": [claim]}], "sources": [{**ANSWER["sources"][0], "id": source_id}]}


def test_a_source_id_is_as_long_as_the_knowledge_core_allows_and_no_longer():
    assert wire.SOURCE_ID_MAX == 64
    for length in (64, 65):
        try:
            k0a_accepts = bool(_k0a_row(id="s" * length))
        except ValueError:
            k0a_accepts = False
        assert (wire.project_frame(_answer_citing("s" * length)) is not None) == k0a_accepts == (length == 64), length
    shown = wire.project_frame(_answer_citing("s" * 64))
    assert shown["sources"][0]["id"] == shown["blocks"][0]["claims"][0]["source_ids"][0] == "s" * 64


@pytest.mark.parametrize("fields", [
    {}, {"url": "https://h.example.invalid/a", "host": "h.example.invalid", "fetched_at": "2026-10-06"},
    {"fetched_at": "2026-10-06T12:30:00Z", "published": "2026-01-31", "stale": True, "cited": True},
    {"tier": "unreviewed", "cls": "", "access": "snippet"}, {"tier": "C", "cls": "vendor", "access": "link_only"},
    {"url": "javascript:alert(1)", "fetched_at": "not a date"}])
def test_every_row_the_knowledge_core_builds_passes_the_projector_unchanged(fields):
    row = _k0a_row(**fields)
    assert wire.project_frame({**ANSWER, "sources": [row]})["sources"] == [row]


@pytest.mark.parametrize("field, value", [
    ("url", "https://h.example.invalid/a"), ("url", "javascript:alert(1)"), ("url", "http://h.example.invalid/"),
    ("url", "https://h.example.invalid/a b"), ("url", "https://h.example.invalid/\U0000200b"), ("url", "https://" + "x" * 592),
    ("url", "https://" + "x" * 593), ("fetched_at", "2026-10-06"), ("fetched_at", "2026-10-06T12:30:00+02:00"),
    ("fetched_at", "not a date"), ("fetched_at", "2026-13-01"), ("published", "2026-02-30x"), ("published", "2026-10-06")])
def test_the_projector_keeps_a_link_or_a_date_exactly_when_the_knowledge_core_does(field, value):
    k0a_keeps = _k0a_row(**{field: value})[field] == value
    assert (wire.project_frame({**ANSWER, "sources": [{**ANSWER["sources"][0], field: value}]}) is not None) == k0a_keeps


def test_a_source_row_carries_closed_values_real_booleans_an_https_link_and_a_date():
    row = ANSWER["sources"][0]
    for broken in ({"tier": "T1"}, {"tier": "x" * 10}, {"cls": "blog"}, {"access": "full"}, {"url": "javascript:alert(1)"},
                   {"url": "http://h.example.invalid/"}, {"fetched_at": "not a date"}, {"published": "2026-13-01"},
                   {"stale": "false"}, {"stale": 0}, {"cited": []}, {"cited": 1}):
        assert wire.project_frame({**ANSWER, "sources": [{**row, **broken}]}) is None, broken
    shown = wire.project_frame(ANSWER)["sources"][0]
    assert tuple(shown) == (*wire.SOURCE_STR_KEYS, "stale", "cited")                       # the row's order, for a golden frame


def test_a_step_frame_carries_a_real_boolean():
    ok = {"seq": 1, "kind": "step", "tool": "market_size", "label": "Checking official statistics", "ok": False}
    assert wire.project_frame(ok)["ok"] is False
    for raw in ("false", "true", 0, 1, None, []):
        assert wire.project_frame({**ok, "ok": raw}) is None, raw


INTENT = {"seq": 1, "kind": "intent", "mode": "guide", "steps": [{"action_id": "leads.view.set", "args": {"k": "v" * 504}, "tier": "T1"}]}


def test_an_intent_steps_args_are_cut_at_the_tables_byte_cap_for_a_known_id():
    assert wire.frame_size(INTENT["steps"][0]["args"], compact=True) == actions.ARGS_JSON_MAX
    assert wire.project_frame(INTENT) is not None
    over = {**INTENT["steps"][0], "args": {"k": "v" * 505}}                                  # a valid id, args one byte over
    assert wire.project_frame({**INTENT, "steps": [over]}) is None


def test_an_intents_mode_is_guide_or_act_and_nothing_else():
    assert wire.project_frame({**INTENT, "mode": "act"})["mode"] == "act"
    for mode in ("execute", "Guide", "", None):
        assert wire.project_frame({**INTENT, "mode": mode}) is None, mode


def test_partial_is_shown_only_when_it_is_true():
    assert wire.project_frame({**ANSWER, "partial": True})["partial"] is True
    for truthy in (1, "yes", [1], "true"):
        assert "partial" not in wire.project_frame({**ANSWER, "partial": truthy}), truthy


def test_a_screen_integer_is_kept_down_to_its_lower_bound_and_not_past_it():
    assert wire.clean_screen({"board": {"shown": -10 ** 9}}) == {"board": {"shown": -10 ** 9}}
    assert wire.clean_screen({"board": {"shown": -10 ** 9 - 1}}) == {}


def test_a_suggestion_is_cut_at_its_cap():
    assert wire.project_frame({**ANSWER, "suggestions": ["s" * 300]}) is not None
    assert wire.project_frame({**ANSWER, "suggestions": ["s" * 301]}) is None


def test_a_nan_or_an_infinity_never_reaches_the_wire():
    for number in (float("nan"), float("inf"), float("-inf")):
        assert wire.project_frame({**INTENT, "steps": [{**INTENT["steps"][0], "args": {"view": number}}]}) is None, number
        refused({"message": "hi", "screen": {"board": {"shown": number}}}, "chat_body")
        with pytest.raises(ValueError):
            wire.frame_size({"a": number})


def test_the_scout_is_a_share_token_or_nothing():
    for token in ("0123456789abcdef" * 2, "a" * 32):
        assert wire.parse_chat_body({"message": "hi", "scout": token}).scout == token
    assert wire.parse_chat_body({"message": "hi", "scout": ""}).scout is None
    for bad in ("a" * 31 + chr(0), "a" * 16 + chr(10) + "a" * 15, "<script>alert(1)</script>", "A" * 32, "g" * 32, "a" * 31,
                "a" * 33, "a" * 32 + chr(10)):
        refused({"message": "hi", "scout": bad}, "chat_body")


def test_the_scout_length_is_a_named_constant_the_stress_plan_reads():
    assert wire.SCOUT_MAX == 32 and wire.parse_chat_body({"message": "hi", "scout": "a" * wire.SCOUT_MAX}).scout == "a" * 32
