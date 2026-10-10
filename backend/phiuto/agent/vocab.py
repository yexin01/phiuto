"""The chat's closed vocabulary: one authored sentence per code, the only words a refusal or a limit ever says.

A SEPARATE dict, not an extension of ``publicview.PUBLIC_VOCAB`` (backend spec section 3): that vocabulary is pinned by equality in
five places this feature must not touch. Every sentence is plain, never echoes what the visitor typed, never names the rule that
fired, and holds no money, provider or ``PHIUTO_`` word (``test_agent_vocab.py`` pins all three). Chat codes only ride the two chat
routes; the client reads the sentence from ``detail``, so there is no second copy to drift."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

CHAT_VOCAB: Mapping[str, str] = MappingProxyType({
    "chat_off": "Ask Phiuto is not switched on here.",
    "chat_paused": "Ask Phiuto is paused for now. Please try again later.",
    "chat_busy": "Ask Phiuto is busy right now. Please try again in a few seconds.",
    "chat_limit_day": "Ask Phiuto has reached its limit for today. Please try again tomorrow.",
    "chat_limit_you": "You have used your questions for today. Please try again tomorrow.",
    "chat_unavailable": "Ask Phiuto is not available right now. Please try again in a moment.",
    "chat_off_topic": ("That is outside what I can help with here. I can help with Phiuto, your scout and your leads, "
                       "selling, and markets."),
    "chat_person": "I look at companies and roles, not named people.",
    "chat_flagged": "I can't help with that message.",
    "chat_failed": "Something went wrong before I could answer. Please try again.",
    "chat_body": "That message could not be read. If it is long, please shorten it and try again.",
    "chat_history": "The earlier messages could not be read. Please start a new conversation.",
    "chat_input_refused": ("That message holds something I can't accept. Please leave out personal numbers, keys and "
                           "contact details, and try again."),
    "chat_block_left_out": "Part of this answer was left out.",
})


class ChatRefused(Exception):
    """A refusal that carries its code and its fixed sentence, never the input that caused it. Not a ``ValueError``: an ``except
    ValueError`` elsewhere must never swallow it. An unknown code raises a ``KeyError`` whose message echoes that code: callers must
    never ``str()`` it into a response or a log."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
        self.detail = CHAT_VOCAB[code]
