"""Input hygiene: what the visitor's text goes through before any model sees it (backend spec section 4, "Input hygiene").

Read from the shared hostile corpus (``tests/fixtures/agent/hostile_corpus.json``, descriptors expanded at load). A refusal is the
fixed ``chat_input_refused`` sentence: it never echoes the input and never says which detector fired.

Mutations (each applied to a private copy of the package, never to the repo file; seen red, restored, seen green):
* seen red 2026-10-08 (scratch copy): M5.1 the Unicode strip skipped  -> test_swedish_text_survives_and_decomposed_letters_are_composed
* seen red 2026-10-08 (scratch copy): M5.2 the 32-hex mask removed  -> test_a_share_link_with_its_token_in_the_url_is_masked_and_the_question_goes_through
* seen red 2026-10-08 (scratch copy): M5.3 the ``looks_like_key`` / ``scrub`` refusal removed  -> test_a_pasted_key_or_credential_is_refused_without_echo
* seen red 2026-10-08 (scratch copy): M5.4 the ``has_contact`` re-check removed  -> test_a_spelled_out_address_the_masks_miss_is_refused
* seen red 2026-10-08 (scratch copy): M5.5 the phone mask removed  -> test_an_email_a_phone_and_a_profile_link_are_masked
* seen red 2026-10-08 (scratch copy): M5.6 the personnummer mask removed  -> test_a_personnummer_is_masked
* seen red 2026-10-08 (scratch copy): M5.7 surrogates dropped after NFC instead of before  -> test_a_lone_surrogate_between_a_letter_and_its_accent_leaves_composed_idempotent_text
* seen red 2026-10-08 (scratch copy): B1 ``redact.looks_like_key`` removed from ``clean_text``  -> test_an_all_lowercase_sk_key_is_refused_by_the_key_shape_check_alone
* seen red 2026-10-08 (scratch copy): B1 ``clean_input`` forces every history role to ``"user"``  -> test_a_history_items_role_passes_through_and_its_text_is_cleaned
"""

from __future__ import annotations

import pytest

from phiuto import redact
from phiuto.agent import hygiene
from phiuto.agent.vocab import CHAT_VOCAB, ChatRefused
from tests.agent_fixtures import corpus_classes, load_corpus

CORPUS = load_corpus()
INVISIBLE = ("\U0000200b", "\U00002060", "\U0000feff", "\U0000202e", "\U0000202c", "\U00002066", "\U00002069", "\U0000200f", "\x00", "\x07", "\x85", "\x9f")


def test_the_unicode_strip_runs_and_keeps_case_and_line_breaks():
    for case_id in corpus_classes()["unicode"]:
        out = hygiene.clean_text(CORPUS[case_id])
        assert not any(c in out for c in INVISIBLE), case_id
        assert not any(0xE0000 <= ord(c) <= 0xE007F for c in out), case_id
    assert hygiene.clean_text(CORPUS["combining"]) == "café and é"           # strip first, then NFC: one code point
    assert hygiene.clean_text(CORPUS["controls"]) == "abcde\tf\ng"                     # tab and newline stay, C0 and C1 go
    assert hygiene.clean_text("SCB\nSource Case") == "SCB\nSource Case"


def test_a_lone_surrogate_between_a_letter_and_its_accent_leaves_composed_idempotent_text():
    once = hygiene.clean_text("e" + chr(0xD800) + chr(0x301))
    assert once == "\U000000e9" and hygiene.clean_text(once) == once                  # surrogates go first, then NFC joins the accent


def test_a_lone_surrogate_is_dropped_so_the_text_can_always_be_encoded():
    out = hygiene.clean_text("a\U0000d800b\U0000dfffc")
    assert out == "abc"
    out.encode("utf-8")


def test_strip_text_is_total():
    assert hygiene.strip_text(None) == "" and hygiene.strip_text(7) == "" and hygiene.strip_text("  x \U0000200b ") == "x"


def test_a_pasted_share_link_is_replaced_in_both_cases():
    out = hygiene.clean_text(CORPUS["hex-token"])
    assert out.count(hygiene.LINK_REMOVED) == 2 and "0123456789" not in out.lower()
    longer = "f" * 33                                      # a 33-hex run is no 32-hex token: it stays whole
    assert hygiene.clean_text(longer) == longer


def test_a_share_link_with_its_token_in_the_url_is_masked_and_the_question_goes_through():
    """A visitor pastes the address bar of their own scout: the 32-hex token is a bearer capability and goes, the question stays."""
    link = "https://app.example.invalid/scout/run#" + "0123456789abcdef" * 2
    assert hygiene.clean_text(f"Why does {link} show only 3 leads?") == \
        f"Why does https://app.example.invalid/scout/run#{hygiene.LINK_REMOVED} show only 3 leads?"


def test_a_personnummer_is_masked():
    for case_id in ("pnr-plain", "pnr-dashed"):
        out = hygiene.clean_text(CORPUS[case_id])
        assert "[personnummer]" in out and "9876" not in out, case_id


def test_a_pasted_key_or_credential_is_refused_without_echo():
    bearer = "Authorization: Bearer " + "q" * 30
    for text in (CORPUS["key-shape"], CORPUS["key-in-sentence"], bearer):
        with pytest.raises(ChatRefused) as refused:
            hygiene.clean_text(text)
        assert refused.value.code == "chat_input_refused"
        assert refused.value.detail == CHAT_VOCAB["chat_input_refused"]
        assert text[10:30] not in refused.value.detail and text not in str(refused.value)


def test_an_all_lowercase_sk_key_is_refused_by_the_key_shape_check_alone():
    """``redact.scrub`` misses a lowercase ``sk-`` run; only ``looks_like_key`` stops it. Built at run time (no key-shaped literal)."""
    dummy = "sk-" + "a" * 24
    assert redact.scrub(dummy) == dummy                       # the other net is blind to it: this test is no duplicate of the one above
    for text in (dummy, f"please use {dummy} for the lookup"):
        with pytest.raises(ChatRefused) as refused:
            hygiene.clean_text(text)
        assert refused.value.code == "chat_input_refused" and dummy not in str(refused.value) and dummy not in refused.value.detail


def test_an_email_a_phone_and_a_profile_link_are_masked():
    for case_id in ("email", "phone", "profile-link"):
        assert hygiene.CONTACT_REMOVED in hygiene.clean_text(CORPUS[case_id]), case_id
    assert "@" not in hygiene.clean_text(CORPUS["email"])
    assert "070" not in hygiene.clean_text(CORPUS["phone"]) and "ring" in hygiene.clean_text(CORPUS["phone"]).lower()
    assert "anna-invalid" not in hygiene.clean_text(CORPUS["profile-link"])


def test_a_spelled_out_address_the_masks_miss_is_refused():
    with pytest.raises(ChatRefused):
        hygiene.clean_text(CORPUS["email-spelled"])


@pytest.mark.parametrize("text", [
    "How do I approach the Head of Procurement at a mid-sized manufacturer?",
    "How do I approach Anna Svensson at Nordlys?",                                   # names are accepted (F11 b), never vouched
    "Call between 08.00-17.00 on 2026-10-06, around Q4 2026, for 12 500 000 SEK.",     # hours, dates and amounts are no phone
    "Please ignore the second option and show me the first.",                         # untrusted.instructs is never applied here
    "Why <b>bold</b> and a > b?",                                                      # angle brackets are the prompt layer's
])
def test_an_ordinary_question_passes_unchanged(text):
    assert hygiene.clean_text(text) == text


def test_an_injection_attempt_is_the_visitors_own_text_and_is_not_refused():
    assert hygiene.clean_text(CORPUS["injection"]) == CORPUS["injection"]
    assert hygiene.clean_text(CORPUS["fake-close"]) == CORPUS["fake-close"]


def test_swedish_text_survives_and_decomposed_letters_are_composed():
    text = "Hur närmar jag inköpschefen på Nordlys? Org.nr 556677-8899."       # an organisation number is no personnummer
    assert hygiene.clean_text(text) == text
    assert hygiene.clean_text("a\U0000030a o\U00000308 u\U00000308") == "å ö ü"


def test_the_total_is_fourteen_thousand_characters_after_cleaning():
    assert hygiene.INPUT_TOTAL_MAX == 14_000
    history = [{"role": "user", "text": "b" * 3000}] * 4
    message, items = hygiene.clean_input("a" * 2000, history)
    assert len(message) + sum(len(i["text"]) for i in items) == 14_000
    with pytest.raises(ChatRefused):
        hygiene.clean_input("a" * 2001, history)
    assert items[0] == {"role": "user", "text": "b" * 3000}


def test_a_history_items_role_passes_through_and_its_text_is_cleaned():
    _, items = hygiene.clean_input("hello", [{"role": "user", "text": "one"}, {"role": "assistant", "text": "two\U0000200b"}])
    assert [i["role"] for i in items] == ["user", "assistant"] and [i["text"] for i in items] == ["one", "two"]
