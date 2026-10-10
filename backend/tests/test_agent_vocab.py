"""The chat's closed vocabulary (backend spec section 3): one authored sentence per code, never money, provider or
``PHIUTO_`` words, never an echo of what the visitor typed.

Mutations:
* seen red 2026-10-08: "out of budget" written into ``chat_busy``  -> test_every_sentence_is_plain_and_free_of_money_provider_and_environment_words
* seen red 2026-10-08: a digit ("in 5 seconds") in a sentence -> test_no_sentence_holds_a_digit_or_a_claim_or_a_vendor_word
* seen red 2026-10-08: the word "model" in a sentence -> test_no_sentence_holds_a_digit_or_a_claim_or_a_vendor_word
* seen red 2026-10-08: ``class ChatRefused(ValueError)`` -> test_a_refusal_is_not_a_value_error_so_no_except_value_error_swallows_it
* seen red 2026-10-08: plain ``dict`` instead of ``MappingProxyType`` -> test_the_vocabulary_is_read_only
* seen red 2026-10-08: ``ChatRefused.detail`` built from anything but the vocabulary  -> test_a_refusal_carries_its_code_and_only_its_fixed_sentence
"""

from __future__ import annotations

import re

import pytest

from phiuto import publicview
from phiuto.agent.vocab import CHAT_VOCAB, ChatRefused

SPEC_CODES = {"chat_off", "chat_paused", "chat_busy", "chat_limit_day", "chat_limit_you", "chat_unavailable", "chat_off_topic",
              "chat_person", "chat_flagged", "chat_failed", "chat_body", "chat_history", "chat_input_refused",
              "chat_block_left_out"}
# STRICT is the strictest existing money-and-provider net; these are the words it does not carry
WORDS = re.compile(r"openai|\bgpt|\bprovider|\btokens?\b|PHIUTO_|\bceiling|\bbudget|\bapi\b|secret|\bpot\b|\bpay", re.I)


def test_the_vocabulary_is_exactly_the_specs_fourteen_codes():
    assert set(CHAT_VOCAB) == SPEC_CODES


def test_the_two_sentences_the_spec_quotes_are_verbatim():
    assert CHAT_VOCAB["chat_off_topic"] == ("That is outside what I can help with here. I can help with Phiuto, your scout and "
                                            "your leads, selling, and markets.")
    assert CHAT_VOCAB["chat_person"] == "I look at companies and roles, not named people."


def test_every_sentence_is_plain_and_free_of_money_provider_and_environment_words():
    for code, sentence in CHAT_VOCAB.items():
        assert publicview.STRICT.search(sentence) is None and WORDS.search(sentence) is None, code
        assert sentence.endswith(".") and "\n" not in sentence and "{" not in sentence and len(sentence) < 160, code


LOCAL_WORDS = re.compile(r"guarantee|accura|\bmodel\b|\bAI\b|claude|openai|gpt|sk-", re.I)


def test_no_sentence_holds_a_digit_or_a_claim_or_a_vendor_word():
    for code, sentence in CHAT_VOCAB.items():
        assert not re.search(r"\d", sentence) and LOCAL_WORDS.search(sentence) is None, code


def test_a_refusal_is_not_a_value_error_so_no_except_value_error_swallows_it():
    assert not issubclass(ChatRefused, ValueError)


def test_the_vocabulary_is_read_only():
    with pytest.raises(TypeError):
        CHAT_VOCAB["chat_off"] = "changed"  # type: ignore[index]


def test_a_refusal_carries_its_code_and_only_its_fixed_sentence():
    for code, sentence in CHAT_VOCAB.items():
        refusal = ChatRefused(code)
        assert (refusal.code, refusal.detail, str(refusal)) == (code, sentence, code)
    with pytest.raises(KeyError):
        ChatRefused("chat_anything_else")
