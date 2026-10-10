"""CPU bounds of the chat's pure functions on hostile text (backend spec section 6, threat T16).

Python's ``re`` holds the GIL for a whole match, so a slow pattern in a pool thread stalls every scout stream for its full duration
(384 ms measured). The controls are linear patterns, the input caps, and calling the nets per block; this file proves them:
Every time here is CPU time (``time.process_time``), never the wall clock: peers run suites on the same machine, and a wall-clock
budget failed 42 of 594 runs of this file under six concurrent copies. The one wall-clock reading, the loop-lag probe, is a ratio of
two medians. (1) no function takes 0.5 s CPU on 64 KiB (a catastrophic-backtracking detector only: a mild quadratic would still pass it) and (2)
the time at 64 KiB over the time at 8 KiB is under 24 (linear is 8, quadratic 64), (3) a per-call ceiling at the real caps, 10x the
median recorded when this file was written and never under 25 ms [S], and a 10x-the-cap linearity row, and (4) the grade worst cases
and the loop-lag probe on the production path, ``answer.resolve_pooled``.

Medians recorded 2026-10-06 on the author's laptop (``RECORDED_MS``): ``clean_text`` on 14,000 characters of prose 14 ms,
``public_chat_text`` on 8,000 characters 10 ms. BE4 re-bases them. Case 2 of the grade test is the one the knowledge core's own
``QUOTE_TEXT_MAX`` bound protects: its mutation (dropping that bound) belongs to K0a's tests.

Mutations seen red 2026-10-08 (scratch copy):
* the label group of ``_HOST_PATH`` made a nested quantifier  -> test_the_cost_of_every_function_is_linear_and_nowhere_near_catastrophic
* ``resolve_pooled`` calling ``resolve`` inline on the loop  -> test_the_event_loop_is_not_stalled_while_resolve_runs_on_the_pool
* seen red 2026-10-08 (scratch copy): L4 ``_WWW``'s bounded ``\\S{1,300}`` made the quantified group ``(?:\\S)*`` that must end before
  white space (quadratic backtracking on a run of "www.")  -> test_the_cost_of_every_function_is_linear_and_nowhere_near_catastrophic[www-dense-strip_links]
  (3,955 ms CPU at 64 KiB; the "www-dense" and "www-host-dense" cases and the ``hosts_in`` row were added in the BE0 lane fix round)
"""

from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from phiuto.agent import actions, answer, chatnet, hygiene
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut
from phiuto.agent.vocab import ChatRefused
from tests.agent_fixtures import load_corpus, net_context
from tests.agent_tables import source, table

CORPUS = load_corpus()
KNOWN, BASE = net_context()
RECORDED_MS = {"clean_text_14k": 14.0, "public_chat_text_8k": 10.0}
KIB = 1024

HOSTILE = {
    "mail-dense": "a@a." * 16384, "scheme-dense": "a:a " * 16384, "host-path-dense": "a.b/" * 16384, "link-open": "[a](" * 16384,
    "bracket-ref": "[a][" * 16384, "phiuto-subject": "Phiuto " * 9362, "phone-dense": "0123 " * 13107,
    "profile-dense": "linkedin.com/" * 5000, "sentence-dense": "A. " * 21845, "known-phrase": "Chris Voss " * 6554,
    "plus-dense": "+1 " * 21845, "apostrophes": "'s " * 21845, "dash-run": "-" * 65536, "paren-dense": "(1" * 32768,
    "angle-dense": "<a" * 32768, "www-dense": "www." * 16384, "www-host-dense": "www.a" * 13108,
    **{case_id: CORPUS[case_id] for case_id in ("dots-words-64k", "digit-chain-64k", "mailbox-run-64k", "spaces-64k", "hex-run-64k",
                                                 "capital-words-64k", "apostrophes-64k", "asterisks-100k", "line-1mb")}}


def _clean(text: str) -> None:
    try:
        hygiene.clean_text(text)
    except ChatRefused:
        pass                                                      # a refusal is an answer: its cost is what is measured


def _one_claim(text: str) -> ChatAnswerOut:
    claim = ClaimOut(text=text, status="inferred", source_ids=[], quote="")
    return ChatAnswerOut(blocks=[BlockOut(claims=[claim])], suggestions=[text], lang="en", draft=False, intent_mode="none", steps=[])


FUNCTIONS = {
    "clean_text": _clean,
    "public_chat_text": lambda t: chatnet.public_chat_text(t, known=[*KNOWN, "Chris Voss"], base_allow=BASE),
    "strip_links": answer.strip_links,
    "hosts_in": lambda t: actions._hosts_in([t])}          # the visitor's text, up to 14,000 characters, split into host tokens


def best_of(function, text: str, runs: int) -> float:
    """CPU seconds (``time.process_time``) of the fastest of ``runs``: a core another process holds adds none of its wait, so the
    budgets below hold on the shared machine the plan runs on (six concurrent copies of this file: 0 failures in 594 runs; the same
    file on the wall clock failed 42)."""
    best = float("inf")
    for _ in range(runs):
        started = time.process_time()
        function(text)
        best = min(best, time.process_time() - started)
    return best


@pytest.mark.parametrize("name", sorted(FUNCTIONS))
@pytest.mark.parametrize("case", sorted(HOSTILE))
def test_the_cost_of_every_function_is_linear_and_nowhere_near_catastrophic(name, case):
    """Under 0.5 s on 64 KiB (a catastrophic-backtracking detector only: a mild quadratic with ``has_contact``'s constant, about
    190 ms at 64 KiB, would pass it), and min-of-5 at 64 KiB over min-of-5 at 8 KiB under 24: 8 is linear, 64 is quadratic. The
    small time is floored at 2 ms so a function that costs nothing on either size cannot fail on noise."""
    function, text = FUNCTIONS[name], HOSTILE[case]
    small, large = best_of(function, text[:8 * KIB], 5), best_of(function, text[:64 * KIB], 3)
    assert large < 0.5, (name, case, round(large * 1000, 1))
    assert large / max(small, 0.002) < 24, (name, case, round(small * 1000, 1), round(large * 1000, 1))


PROSE = "Ask about the buyer's problem first, then who owns the budget. " * 300


def test_the_per_call_ceilings_at_the_real_caps():
    clean = sorted(best_of(_clean, PROSE[:14_000], 1) for _ in range(5))[2] * 1000
    net = sorted(best_of(FUNCTIONS["public_chat_text"], PROSE[:8_000], 1) for _ in range(5))[2] * 1000
    assert clean <= max(25.0, 10 * RECORDED_MS["clean_text_14k"]), clean
    assert net <= max(25.0, 10 * RECORDED_MS["public_chat_text_8k"]), net


NOT_THERE = "this sentence is nowhere in any source at all"


def _grading(text_sizes: list[int]):
    """24 claims, each citing every source, each with a quote that grounds in none: every cited source is scanned."""
    texts = [("The statistics office counted open roles in Sweden. " * (n // 50 + 1))[:n] for n in text_sizes]
    t = table(*[source(f"s{i}", text=text) for i, text in enumerate(texts)])
    ids = [f"s{i}" for i in range(len(texts))]
    claims = [ClaimOut(text=f"Claim number {i}.", status="stated", source_ids=ids, quote=NOT_THERE) for i in range(24)]
    out = ChatAnswerOut(blocks=[BlockOut(claims=claims)], suggestions=[], lang="en", draft=False, intent_mode="none", steps=[])
    return out, t


def test_the_two_worst_grade_cases_stay_under_fifty_milliseconds():
    """Case 1: 24 claims each citing all of 12 sources of 17 KB. Case 2: 24 claims on one 2,400,000-character source (only the first
    ``QUOTE_TEXT_MAX`` characters are ever normalised)."""
    for sizes in ([17_000] * 12, [2_400_000]):
        best = float("inf")
        for _ in range(3):                                           # a fresh table each time: the first use normalises
            out, t = _grading(sizes)
            started = time.process_time()
            resolved = answer.resolve(out, t, tool_calls=1)
            best = min(best, time.process_time() - started)
        assert best < 0.05, (len(sizes), round(best * 1000, 1))
        assert {c["status"] for b in resolved.answer["blocks"] for c in b["claims"]} == {"inferred"}


def _worst_gap(inline: bool) -> float:
    """The worst gap between two ticks of a 5 ms ticker while ``resolve`` runs on a table beyond what a real turn can read (30 pages of
    150 KB): through ``resolve_pooled`` (production) or inline on the loop (the mutant)."""
    out, t = _grading([150_000] * 30)                                # a fresh table each time: the first use normalises

    async def probe() -> float:
        loop, gaps, stop = asyncio.get_running_loop(), [], False

        async def ticker() -> None:
            last = loop.time()
            while not stop:
                await asyncio.sleep(0.005)
                gaps.append(loop.time() - last)
                last = loop.time()

        task = asyncio.create_task(ticker())
        await asyncio.sleep(0.03)
        pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="plane")
        try:
            if inline:
                answer.resolve(out, t, tool_calls=1)
            else:
                await answer.resolve_pooled(pool, out, t, tool_calls=1)
        finally:
            pool.shutdown()
        await asyncio.sleep(0.03)
        stop = True
        await task
        return max(gaps)

    return asyncio.run(probe())


LOOP_RATIO = 3          # [S] the inline gap must be this many times the pooled one: measured 6 to 20 under load 19


def test_the_event_loop_is_not_stalled_while_resolve_runs_on_the_pool():
    """A RATIO of two medians of three, because an absolute line flakes on a loaded machine (correct code showed 101 ms against a 100 ms
    line; the inline mutant 270 to 600 ms). The structural proof that ``resolve`` leaves the loop thread is Task 8's thread-name test."""
    pooled = sorted(_worst_gap(False) for _ in range(3))[1]
    inline = sorted(_worst_gap(True) for _ in range(3))[1]
    assert pooled * LOOP_RATIO < inline, (round(pooled * 1000), round(inline * 1000))


def test_the_functions_stay_linear_at_ten_times_the_real_caps():
    """The cap of the message is 2,000 characters and of an answer 8,000: ten times each, on hostile units, in CPU time."""
    for unit in ("*", "a.", "0123 ", "a@a."):
        small, large = best_of(_clean, (unit * 2000)[:2_000], 5), best_of(_clean, (unit * 20_000)[:20_000], 3)
        assert large / max(small, 0.002) < 24, ("clean_text", unit, round(small * 1000, 1), round(large * 1000, 1))
    for unit in ("A. ", "Phiuto ", "Voss ", "a.b "):
        small, large = best_of(FUNCTIONS["public_chat_text"], (unit * 8000)[:1_600], 5), best_of(FUNCTIONS["public_chat_text"], (unit * 8000)[:16_000], 3)
        assert large / max(small, 0.002) < 24, ("public_chat_text", unit, round(small * 1000, 1), round(large * 1000, 1))


@pytest.mark.parametrize("case", sorted(HOSTILE))
def test_resolve_is_quick_on_every_hostile_case_and_its_answer_is_plain_json(case):
    """``resolve`` on one claim and one suggestion of ``case`` (cut to 64 KiB): under 0.5 s and a serialisable answer."""
    started = time.process_time()
    resolved = answer.resolve(_one_claim(HOSTILE[case][:64 * KIB]), table(source("s1")), tool_calls=1)
    assert time.process_time() - started < 0.5 and json.dumps(resolved.answer)
