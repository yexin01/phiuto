"""Many threads calling the same pure function get exactly what one thread gets (ST-06): ``resolve`` and the nets run on
the plane's pool, and the handbook index and the ``Knowledge`` object are shared by every turn of the process.

The switch interval is cut to one microsecond for the test, so the interpreter changes threads inside the functions
rather than between calls; threads start together on a barrier and walk the inputs in different orders.
"""

from __future__ import annotations

import functools
import sys
import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from phiuto.agent import actions, answer, chatnet, hygiene, wire
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut
from phiuto.agent.vocab import ChatRefused
from phiuto.knowledge import Knowledge
from phiuto.knowledge.claims import ProposedClaim, grade
from phiuto.knowledge.hygiene import normalise_text
from phiuto.knowledge.limits import DEFAULT_TOOL_CAPS, TurnCaps
from tests.agent_tables import QUOTE, source, table
from tests.stress.fuzz import Fuzz, scaled
from tests.test_public_mode import public_config

THREADS = 8                         # [S] the default live-turn count (profiles.CHAT_MAX_TURNS_DEFAULT) is also 8
KNOWN = ["Acme Industrial AB", "Mira Holmqvist", "Nordic Steel Oy"]


@functools.lru_cache(maxsize=1)
def _knowledge() -> Knowledge:
    """One loaded handbook for the whole file, built on first use (never at import)."""
    return Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)


def _refusal_or(fn: Callable[[Any], object]) -> Callable[[Any], object]:
    def call(value: Any) -> object:
        try:
            return fn(value)
        except ChatRefused as refusal:
            return ("refused", refusal.code)
    return call


def _grade(text: str) -> object:
    claims = [ProposedClaim(text, ("s1", "s2"), QUOTE), ProposedClaim(text[:40], ("s9",), text[:60])]
    return grade(claims, table(source("s1"), source("s2", tier="unreviewed")))


def _resolve(text: str) -> object:
    out = ChatAnswerOut(blocks=[BlockOut(claims=[ClaimOut(text=text, status="stated", source_ids=["s1"], quote=QUOTE)])],
                        suggestions=[text[:80]], lang="en", draft=False, intent_mode="none", steps=[])
    return answer.resolve(out, table(source("s1")), tool_calls=1, client_actions=sorted(actions.ACTION_IDS)).answer


FUNCTIONS: dict[str, Callable[[Any], object]] = {
    "normalise_text": normalise_text,
    "clean_text": _refusal_or(hygiene.clean_text),
    "public_chat_text": lambda t: chatnet.public_chat_text(t, known=KNOWN),
    "parse_chat_body": _refusal_or(lambda t: wire.parse_chat_body({"message": t, "screen": {"board": {"view": t[:30]}}})),
    "static_answer": lambda t: _knowledge().static_answer(t),
    "search": lambda t: _knowledge().handbook.index.search(t, limit=5),
    "grade": _grade,
    "resolve": _resolve,
}


def _inputs(name: str) -> list[str]:
    stream = Fuzz(f"threads_{name}")
    phrases = [*KNOWN, "the buyer's budget", "Phiuto costs", "What is a lead?", "Ask about the renewal date."]
    return [" ".join(stream.pick(phrases) if stream.rng.random() < 0.6 else stream.text(40) for _ in range(stream.rng.randint(1, 8)))
            for _ in range(scaled(40))]


@pytest.fixture
def fast_switching() -> Iterator[None]:
    """Thread switches every microsecond for the duration of one test, then the interval it had."""
    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        yield
    finally:
        sys.setswitchinterval(before)


@pytest.mark.parametrize("name", sorted(FUNCTIONS))
def test_threads_calling_a_pure_function_get_what_one_thread_gets(name: str, fast_switching: None) -> None:
    """Seen red 2026-10-09 (scratch copy) (mutant: ``Index.search`` keeps its hits in one list on the shared index, cleared per call)."""
    fn, inputs = FUNCTIONS[name], _inputs(name)
    expected = [repr(fn(value)) for value in inputs]
    barrier = threading.Barrier(THREADS)
    results: dict[int, list[str]] = {}

    def worker(shift: int) -> None:
        order = inputs[shift:] + inputs[:shift]
        barrier.wait()
        got = [repr(fn(value)) for value in order]
        results[shift] = got[len(inputs) - shift:] + got[:len(inputs) - shift]

    threads = [threading.Thread(target=worker, args=(k * 7 % len(inputs),)) for k in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(results) == THREADS and all(got == expected for got in results.values()), name


def test_turn_caps_admit_exactly_each_cap_under_a_storm_of_threads(fast_switching: None) -> None:
    caps = TurnCaps()
    tools = sorted(DEFAULT_TOOL_CAPS)
    won: list[str] = []
    barrier = threading.Barrier(4 * THREADS)

    def worker(k: int) -> None:
        barrier.wait()
        for step in range(40):
            tool = tools[(k + step) % len(tools)]
            if caps.take(tool):
                won.append(tool)

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(4 * THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert {tool: won.count(tool) for tool in tools} == dict(DEFAULT_TOOL_CAPS)
    assert all(caps.left(tool) == 0 for tool in tools)
