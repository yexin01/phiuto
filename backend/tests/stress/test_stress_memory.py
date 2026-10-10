"""Memory of the W1 functions: the peak for an input at its cap, the peak for one ten times past it, and what a
thousand distinct inputs leave behind (ST-05, PY-14, PY-15). ``tracemalloc`` only; inputs are built before measuring.

Multiples are of ``sys.getsizeof`` of the input and are starting values [S] about four times what was measured on
2026-10-07 (in brackets), because CPython's allocator, not the code, sets the last factor of two.
"""

from __future__ import annotations

import functools
import sys
from collections.abc import Callable
from typing import Any

import pytest

from phiuto.agent import chatnet, hygiene, wire
from phiuto.agent.vocab import ChatRefused
from phiuto.knowledge import Knowledge, retrieval
from phiuto.knowledge.hygiene import normalise_text
from phiuto.knowledge.limits import FENCE_INPUT_MAX
from phiuto.knowledge.sources import SourceTable, fence
from tests.stress.fuzz import Fuzz, peak_alloc, retained_growth
from tests.test_public_mode import public_config

RETAINED_SLACK = 64 * 1024        # [S] bytes a thousand distinct calls may leave behind (a bounded re or fold cache warming)
PAST_CAP_PEAK_MAX = 2.0           # [S] peak for ten times the cap over the peak at the cap: the part past the cap is never read
WORDS = ("the", "buyer", "asks", "about", "price", "budget", "timeline", "Sweden", "market", "roles", "lead", "scout", "offer",
         "pilot", "renewal", "procurement", "Acme", "Industrial", "contract", "risk", "quarter", "orders", "2025", "4,300", "30%",
         "Malmo" + chr(0x0308), "Ume" + chr(0x00E5))       # a decomposed letter: NFC must build a new string, so a cache keeps it


def _quiet(fn: Callable[[Any], object]) -> Callable[[Any], object]:
    def call(value: Any) -> object:
        try:
            return fn(value)
        except ChatRefused as refusal:
            return refusal.code                              # a refusal is an answer: its memory is what is measured
    return call


def _no_surrogates(text: str) -> str:
    return "".join(c for c in text if not 0xD800 <= ord(c) <= 0xDFFF)


def _soup(n: int, stream_name: str) -> str:
    stream = Fuzz(stream_name, seed=2)
    return _no_surrogates("".join(stream.atom() for _ in range(n)))[:n]


def _page() -> Any:
    return SourceTable().register("page", host="a.example.invalid", tier="B", access="read")


@functools.lru_cache(maxsize=1)
def _knowledge() -> Knowledge:
    """One loaded handbook for the whole file, built on first use (never at import)."""
    return Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)


CAPPED: dict[str, tuple[Callable[[Any], object], int, float]] = {      # function, cap in characters, peak multiple [S] (measured)
    "normalise_text": (normalise_text, 14_000, 12.0),                                        # (2.8)
    "clean_text": (_quiet(hygiene.clean_text), 2_000, 32.0),                                 # (8.5)
    "public_chat_text": (lambda t: chatnet.public_chat_text(t), 8_000, 80.0),                # (21)
    "parse_chat_body": (_quiet(lambda t: wire.parse_chat_body({"message": t[:2_000], "history": [{"role": "user", "text": t}] * 4})),
                        3_000, 32.0),                                                        # (7.9)
    "static_answer": (lambda t: _knowledge().static_answer(t), 4_000, 32.0),                                 # (about 4)
    "search": (lambda t: _knowledge().handbook.index.search(t), 4_000, 24.0),                                # (6.2)
    "fence": (lambda t: fence(_page(), t), FENCE_INPUT_MAX, 20.0),                           # (4.6)
}


@pytest.mark.parametrize("name", sorted(CAPPED))
def test_the_peak_for_an_input_at_its_cap_is_a_small_multiple_of_the_input(name: str) -> None:
    fn, cap, multiple = CAPPED[name]
    text = _soup(cap, f"peak_{name}")
    fn(text)                                                     # warm: imports, compiled patterns, lazy tables
    peak = peak_alloc(lambda: fn(text))
    assert peak <= multiple * sys.getsizeof(text), (name, peak, sys.getsizeof(text))


def test_a_body_ten_times_past_the_fence_input_cap_costs_the_memory_of_the_cap() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``fence`` reads ``body`` instead of ``body[:FENCE_INPUT_MAX]``)."""
    page = "Buyers ask about price and timing. " * (60 * FENCE_INPUT_MAX // 35)
    at_cap = peak_alloc(lambda: fence(_page(), page[:FENCE_INPUT_MAX]))
    past = peak_alloc(lambda: fence(_page(), page[:10 * FENCE_INPUT_MAX]))
    assert past <= PAST_CAP_PEAK_MAX * at_cap, (at_cap, past)


def _distinct(count: int, stream_name: str) -> list[str]:
    """``count`` distinct sentences over a fixed vocabulary: every input is new, every word is not (so a bounded per-word
    cache of an existing module fills during the warm-up and only a cache keyed on the whole text grows)."""
    stream = Fuzz(stream_name, seed=3)
    return [f"{i} " + " ".join(stream.pick(WORDS) for _ in range(stream.rng.randint(5, 40))) + "." for i in range(count)]


GROWTH: dict[str, Callable[[Any], object]] = {
    "normalise_text": normalise_text, "strip_text": hygiene.strip_text, "clean_text": _quiet(hygiene.clean_text),
    "public_chat_text": lambda t: chatnet.public_chat_text(t, known=["Acme Industrial AB"]),
    "parse_chat_body": _quiet(lambda t: wire.parse_chat_body({"message": t})), "static_answer": lambda t: _knowledge().static_answer(t),
    "search": lambda t: _knowledge().handbook.index.search(t), "tokens": retrieval.tokens, "fence": lambda t: fence(_page(), t),
}


@pytest.mark.parametrize("name", sorted(GROWTH))
def test_a_thousand_distinct_inputs_leave_nothing_behind(name: str) -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``normalise_text`` keeps every result in a dict on the function, keyed on the text)."""
    growth = retained_growth(GROWTH[name], _distinct(1_020, f"growth_{name}"))
    assert growth <= RETAINED_SLACK, (name, growth)
