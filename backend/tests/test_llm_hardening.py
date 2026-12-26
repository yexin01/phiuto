"""The model seam holds the money it guards against what the provider really bills (ledger Ruling 37; L1 brief and
its REVISIONS 2-7; docs/security/HANDOFF-v1-public-mode.md §6).

Offline evidence only: the real installed SDK over a fake HTTP layer (``httpx.MockTransport``), the pattern of
tests/test_llm_contract.py. What is proven here:

* billed-but-unmetered work — the SDK retries nothing itself; OUR loop retries, and every attempt that may have been
  billed (a timeout, a lost connection, a 5xx, a cancel) stays booked at its worst case, while an answer replaces its
  reservation with what it really cost and a 4xx refusal costs nothing;
* the budget check reserves a call's worst case inside the concurrency semaphore, so calls in flight together can
  never jointly pass a ceiling they would each pass alone — and a call that meets only their holds waits for them to
  settle rather than being refused, so worst cases that settle far lower never end a run's spending early;
* a visitor's scout that runs out of time is reported as out of time, not out of budget;
* the price of a search follows the tool that ran, a response's ``service_tier`` scales what it cost, and
  ``price_for`` never prices an unknown model as a cheaper family;
* ``_degrade`` never drops the output ceiling or the end-user identifier, ``blocked_domains`` is never sent, and only
  a 400 about replayed state may flip a run to stored state;
* stored responses are deleted, a visitor's call gets no more time than the run has left, and the errors that end a
  run are marked ``fatal``;
* ``llm.soft``: the one soft-fail rule the seams share.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import random
import re
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import httpx
import openai
import pytest

import phiuto.llm as llm_module
from phiuto import documents, tenancy
from phiuto.config import (FAST_MODELS, PRICES_USD, STRONG_MODELS, UNKNOWN_MODEL_PRICE_USD, UNKNOWN_PRO_PRICE_USD,
                           USD_PER_WEB_SEARCH_CALL, USD_PER_WEB_SEARCH_PREVIEW_CALL, USD_TO_EUR, Settings, price_for)
from phiuto.engine import RunHandle
from phiuto.llm import (MAX_OUTPUT_TOKENS, RETRIES, SEARCH_CONTENT_TOKENS_EST, BudgetExceeded, LLMFatal,
                        LLMUnavailable, Meter, OpenAILLM, OutOfTime, SearchOptions, ToolSpec, soft)
from phiuto.models import CostLine, RunOptions, RunResult
from phiuto.offline import OfflineLLM
from phiuto.understand import worst_case_transcription_eur
from phiuto.schemas import CandidatesOut, PersonMentionsOut, QuoteCheckOut
from phiuto.store import Store
from tests.conftest import SITE, _run, canary_key
from tests.test_public_mode import VISITOR, public_config, public_runs, until

SYS, USER = "s" * 400, "u" * 400          # 100 + 100 input tokens by the seam's four-characters-a-token estimate
EST_IN = 200
NO = json.dumps({"supported": False, "quote": "", "date": ""})


def _wire(model: str, text: str = NO, *, tokens: tuple[int, int] = (1000, 200), searches: int = 0,
          service_tier: str | None = None, status: str = "completed", rid: str = "resp_1") -> dict:
    output: list[dict] = [{"type": "web_search_call", "id": f"ws_{n}", "status": "completed",
                           "action": {"type": "search", "query": f"query {n}"}} for n in range(searches)]
    output.append({"type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
                   "content": [{"type": "output_text", "text": text, "annotations": []}]})
    body = {"id": rid, "object": "response", "created_at": 1, "status": status, "model": model, "output": output,
            "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": tokens[0], "output_tokens": tokens[1], "total_tokens": sum(tokens),
                      "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}}
    if service_tier is not None:
        body["service_tier"] = service_tier
    return body


def _error(status: int, message: str, *, code: str | None = None, param: str | None = None,
           headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(status, headers=headers,
                          json={"error": {"message": message, "type": "invalid_request_error", "param": param,
                                          "code": code}})


def _llm(handler: Callable[[httpx.Request], Any], *, budget: float = 1.0,
         **settings: Any) -> tuple[OpenAILLM, list[dict]]:
    """``handler`` gets the REQUEST (sync or async), so a test can read a request's path, method and time-out."""
    sent: list[dict] = []

    def record(request: httpx.Request) -> Any:
        if request.method == "POST" and request.content:
            sent.append(json.loads(request.content))
        return handler(request)
    client = httpx.AsyncClient(transport=httpx.MockTransport(record))
    llm = OpenAILLM(Settings(openai_api_key=canary_key(), **settings), budget_eur=budget, http_client=client)
    llm.retry_backoff_s = 0.0          # the retry policy is under test, not the wall clock
    return llm, sent


def _body(request: httpx.Request) -> dict:
    return json.loads(request.content) if request.content else {}


def _eur(model: str, tokens_in: int, tokens_out: int, searches: int = 0, *, search_usd: float = USD_PER_WEB_SEARCH_CALL,
         factor: float = 1.0) -> float:
    usd_in, _cached, usd_out = price_for(model)
    return ((tokens_in * usd_in + tokens_out * usd_out) * factor / 1e6 + searches * search_usd) * USD_TO_EUR


def _worst_structured(model: str, tier: str = "fast") -> float:
    """What one attempt of a ``structured`` call of (SYS, USER) is reserved at: its input estimate and its ceiling."""
    return _eur(model, EST_IN, MAX_OUTPUT_TOKENS[tier])


# ── 1. billed but unmetered: our own retry loop charges every attempt that may have been billed ───────────────────


def test_the_provider_client_retries_nothing_behind_the_meters_back(monkeypatch):
    built: list[dict] = []
    real = openai.AsyncOpenAI

    def spy(**kwargs: Any) -> Any:
        built.append(kwargs)
        return real(**kwargs)
    monkeypatch.setattr(openai, "AsyncOpenAI", spy)
    llm = OpenAILLM(Settings(openai_api_key=canary_key()), budget_eur=1.0,
                    http_client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    assert built and built[0]["max_retries"] == 0, "an SDK retry is billed and never metered"
    asyncio.run(llm.aclose())


def test_a_retried_server_error_is_charged_per_lost_attempt_and_the_answer_at_its_actual():
    def handler(request: httpx.Request) -> httpx.Response:
        if len(sent) < 3:
            return _error(500, "The server had an error while processing your request.", code="server_error")
        return httpx.Response(200, json=_wire(_body(request)["model"]))
    llm, sent = _llm(handler, model_fast="gpt-6-luna")
    asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    line = llm.meter.lines["s"]
    assert len(sent) == 3, "two lost attempts, then the answer"
    assert (line.calls, line.input_tokens, line.output_tokens) == (3, 2 * EST_IN + 1000, 2 * 8_000 + 200)
    assert line.est_eur == pytest.approx(2 * _worst_structured("gpt-6-luna") + _eur("gpt-6-luna", 1000, 200), abs=1e-5)
    assert llm.meter.held == {}, "the answer replaced its reservation; nothing is left in flight"


def test_a_call_that_times_out_every_time_is_billed_at_its_worst_case_and_surfaces_as_before():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no answer", request=request)
    llm, sent = _llm(handler, model_fast="gpt-6-luna")
    with pytest.raises(openai.APITimeoutError):                  # the same exception the SDK's own retries ended on
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert len(sent) == 2, "no other model to ask: one repeat, for each wait is the whole time-out"
    line = llm.meter.lines["s"]
    assert (line.calls, line.output_tokens) == (2, 2 * 8_000)
    assert line.est_eur == pytest.approx(2 * _worst_structured("gpt-6-luna"), abs=1e-5)
    assert llm.meter.held == {}


def test_a_refusal_before_any_work_is_retried_where_the_sdk_would_and_costs_nothing():
    def rate_limited(request: httpx.Request) -> httpx.Response:
        if len(sent) < 3:
            return _error(429, "Rate limit reached for requests", code="rate_limit_exceeded")
        return httpx.Response(200, json=_wire(_body(request)["model"]))
    llm, sent = _llm(rate_limited, model_fast="gpt-6-luna")
    asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert len(sent) == 3 and llm.meter.lines["s"].calls == 1, "a 429 was refused before the model ran: not billed"
    assert llm.meter.lines["s"].est_eur == pytest.approx(_eur("gpt-6-luna", 1000, 200), abs=1e-5)
    always, sent2 = _llm(lambda r: _error(429, "Rate limit reached", code="rate_limit_exceeded"), model_fast="gpt-6-luna")
    with pytest.raises(openai.RateLimitError):                   # transient: the SDK's own exception, as before
        asyncio.run(always.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert len(sent2) == RETRIES + 1 and "s" not in always.meter.lines and always.meter.held == {}


def test_a_retry_after_longer_than_two_minutes_is_not_waited_for():
    llm, sent = _llm(lambda r: _error(503, "Slow down", code="server_error", headers={"retry-after": "600"}),
                     model_fast="gpt-6-luna")
    started = time.monotonic()
    with pytest.raises(openai.InternalServerError):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert len(sent) == 1 and time.monotonic() - started < 5, "the SDK's rule: a Retry-After over 120 s ends it"
    assert llm.meter.lines["s"].calls == 1, "a 5xx may have run the model: the lost attempt stays booked"


@pytest.mark.parametrize("after, wait", [("30", 30.0), ("90", 90.0), ("120", 120.0), ("121", None)])
def test_a_retry_after_of_up_to_two_minutes_is_waited_exactly_as_the_sdk_waits_it(after: str, wait: float | None):
    """L1 review M-1: the pinned SDK honours a Retry-After up to MAX_RETRY_AFTER_DELAY (120 s) exactly; the loop
    waited it only up to 60 s, and between the two retried sooner than the server asked."""
    llm, _sent = _llm(lambda r: httpx.Response(200, json=_wire("gpt-6-luna")))
    response = httpx.Response(429, headers={"retry-after": after},
                              request=httpx.Request("POST", "https://api.openai.com/v1/responses"))
    assert llm._retry_delay(openai.RateLimitError("Rate limit reached", response=response, body=None), 0) == wait  # noqa: SLF001


@pytest.mark.parametrize("fails", ["503", "connect"])
def test_a_rung_that_does_not_answer_is_passed_over_and_asked_again_later(monkeypatch, fails: str):
    """An overloaded first model ended every call of the run: only a MISSING model moved the ladder. And asked in full by
    every call, it spent the run's money on attempts nobody answered."""
    clock, down = [1000.0], [True]
    monkeypatch.setattr(llm_module, "time", SimpleNamespace(monotonic=lambda: clock[0], time=time.time))

    def handler(request: httpx.Request) -> httpx.Response:
        model = _body(request)["model"]
        if model != FAST_MODELS[0] or not down[0]:
            return httpx.Response(200, json=_wire(model))
        if fails == "connect":
            raise httpx.ConnectError("no route", request=request)
        return _error(503, "The server is overloaded.", code="server_error")
    llm, sent = _llm(handler)

    def asked() -> list[str]:
        sent.clear()
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
        return [b["model"] for b in sent]
    first, second = FAST_MODELS[:2]
    assert asked() == [first] * (RETRIES + 1) + [second]
    assert asked() == [second], "it has just been found down"
    clock[0] += llm_module.MODEL_REST_S
    assert asked() == [first, second] and asked() == [second], "one request finds out whether it is back"
    clock[0] += llm_module.MODEL_REST_S
    down[0] = False
    assert asked() == [first] and asked() == [first]


def test_calls_at_once_do_not_each_find_out_that_a_model_is_down():
    """Six companies are read at a time: each asked the dead model four times, at its worst-case price."""
    llm, sent = _llm(lambda r: _error(503, "The server is overloaded.", code="server_error")
                     if _body(r)["model"] == FAST_MODELS[0] else httpx.Response(200, json=_wire(_body(r)["model"])))

    async def six():
        await asyncio.gather(*(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast") for _ in range(6)))
        sent.clear()
        await asyncio.gather(*(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast") for _ in range(6)))
        assert [b["model"] for b in sent] == [FAST_MODELS[1]] * 6
        llm._resting[FAST_MODELS[0]] = 0.0          # noqa: SLF001 - its rest is over
        sent.clear()
        await asyncio.gather(*(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast") for _ in range(6)))
        assert [b["model"] for b in sent].count(FAST_MODELS[0]) == 1
    asyncio.run(six())
    assert llm.meter.held == {}


def test_a_provider_that_is_down_is_asked_once_per_later_rung_and_is_no_missing_model():
    llm, sent = _llm(lambda r: _error(503, "The server is overloaded.", code="server_error"))
    with pytest.raises(openai.InternalServerError):                    # not LLMFatal: it passes by itself
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert [b["model"] for b in sent] == [FAST_MODELS[0]] * (RETRIES + 1) + FAST_MODELS[1:]


def _limited() -> httpx.Response:
    return _error(429, "Rate limit reached for requests", code="rate_limit_exceeded")


def _asked(sent: list[dict]) -> list[str]:
    return [b["model"] for b in sent]


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=_wire(_body(request)["model"]))


def _one(llm: OpenAILLM) -> Any:
    return asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))


def test_a_stand_in_that_is_only_rate_limited_loses_no_call():
    """Rung 1 is down and the next refuses the first burst: each call it refused once was lost."""
    refusals = [6]

    def handler(request: httpx.Request) -> httpx.Response:
        if _body(request)["model"] == FAST_MODELS[0]:
            return _error(503, "The server is overloaded.", code="server_error")
        if refusals[0]:
            refusals[0] -= 1
            return _limited()
        return _ok(request)
    llm, _sent = _llm(handler)

    async def twelve() -> None:
        await asyncio.gather(*(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast") for _ in range(12)))
    asyncio.run(twelve())
    assert refusals == [0] and llm.meter.held == {}


def test_a_rung_that_refuses_to_the_end_is_passed_on_from_and_not_rested():
    first, second, third = FAST_MODELS
    llm, sent = _llm(lambda r: _limited() if _body(r)["model"] == first else _ok(r))
    _one(llm)
    assert _asked(sent) == [first] * (RETRIES + 1) + [second] and llm._resting == {}          # noqa: SLF001
    assert llm.meter.lines["s"].calls == 1, "a pace refusal costs nothing"
    none, sent = _llm(lambda r: _limited())
    with pytest.raises(openai.RateLimitError):                 # no rung left: the 429, as before
        _one(none)
    assert _asked(sent) == [m for m in (first, second, third) for _ in range(RETRIES + 1)]
    assert "s" not in none.meter.lines and none.meter.held == {}


@pytest.mark.parametrize("refused", [1, RETRIES + 1])
def test_the_one_call_that_tries_a_rested_model_again_is_retried_on_a_429(refused: int):
    """The probe put the rest on the model itself, then read it as another call's and gave up after one 429."""
    first, second = FAST_MODELS[:2]
    llm, sent = _llm(lambda r: _limited() if _body(r)["model"] == first and len(sent) <= refused else _ok(r))
    llm._resting[first] = 0.0          # noqa: SLF001 - its rest is over
    _one(llm)
    assert _asked(sent) == ([first, first] if refused == 1 else [first] * (RETRIES + 1) + [second])
    assert llm._resting == {}, "it answers, so it is not rested"          # noqa: SLF001


def test_a_call_waiting_to_retry_turns_to_the_next_rung_when_another_has_found_the_model_down():
    first, second = FAST_MODELS[:2]

    def handler(request: httpx.Request) -> httpx.Response:
        if _body(request)["model"] != first:
            return _ok(request)
        llm._resting[first] = time.monotonic() + 60          # noqa: SLF001 - another call's 503, meanwhile
        return _limited()
    llm, sent = _llm(handler)
    _one(llm)
    assert _asked(sent) == [first, second]


def test_a_model_that_never_answers_is_waited_for_once_and_then_passed_over():
    """It was asked four times a call, 180 s and a worst-case price each, until the ceiling was booked out."""
    first, second = FAST_MODELS[:2]

    def handler(request: httpx.Request) -> httpx.Response:
        if _body(request)["model"] == first:
            raise httpx.ReadTimeout("no answer", request=request)
        return _ok(request)
    llm, sent = _llm(handler)
    for _ in range(12):
        _one(llm)
    assert _asked(sent) == [first] + [second] * 12 and llm.meter.held == {}
    assert llm.meter.total_eur == pytest.approx(_worst_structured(first) + 12 * _eur(second, 1000, 200), abs=1e-3)


def test_a_call_waits_out_two_silent_requests_at_most():
    """Each is the whole time-out of the run's clock. With another model awake: that one, once; with none: once more."""
    first, second, third = FAST_MODELS

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("no answer", request=request)
    llm, sent = _llm(handler)
    for asked in ([first, second], [third, third], [first, first]):
        sent.clear()
        with pytest.raises(openai.APITimeoutError):
            _one(llm)
        assert _asked(sent) == asked
    llm, sent = _llm(handler)
    llm._resting[third] = time.monotonic() + 60          # noqa: SLF001 - no other left to turn to after the second
    with pytest.raises(openai.APITimeoutError):
        _one(llm)
    assert _asked(sent) == [first, second]


def test_a_lost_connection_is_retried_before_the_next_rung_is_asked():
    first, second = FAST_MODELS[:2]

    def handler(request: httpx.Request) -> httpx.Response:
        if _body(request)["model"] == first:
            raise httpx.ReadError("connection reset", request=request)
        return _ok(request)
    llm, sent = _llm(handler)
    _one(llm)
    assert _asked(sent) == [first] * (RETRIES + 1) + [second] and first in llm._resting          # noqa: SLF001


def test_the_only_model_there_is_keeps_its_retries_after_it_has_been_rested():
    llm, sent = _llm(lambda r: _ok(r) if len(sent) > 2 else _lose(r), model_fast="gpt-6-luna")
    llm._resting["gpt-6-luna"] = 0.0          # noqa: SLF001 - its rest is over
    _one(llm)
    assert len(sent) == 3


def _lose(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadError("connection reset", request=request)


def test_a_background_job_turns_to_the_next_rung_only_where_none_can_have_been_made():
    first, second = STRONG_MODELS[:2]

    def handler(request: httpx.Request) -> httpx.Response:
        if _body(request)["model"] == first:
            return _limited()
        raise httpx.ReadTimeout("no answer", request=request)          # this POST may have made its job
    llm, sent = _llm(handler, budget=50.0)
    with pytest.raises(openai.APITimeoutError):
        asyncio.run(_deep(llm))
    assert _asked(sent) == [first] * (RETRIES + 1) + [second] and llm.meter.held == {}


@pytest.mark.parametrize("lost", [httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout])
def test_a_request_that_was_never_sent_costs_nothing(lost):
    def handler(request: httpx.Request) -> httpx.Response:
        raise lost("never left this machine", request=request)
    llm, sent = _llm(handler, model_fast="gpt-6-luna")
    with pytest.raises(openai.APIConnectionError):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert len(sent) == RETRIES + 1 and llm.meter.total_eur == 0 and llm.meter.held == {}


@pytest.mark.parametrize(("kind", "body"), [
    ("text/html", b"<html>Sign in to this network</html>"), ("application/json", b"<html>proxy</html>"),
    ("application/json", b"{}"), ("application/json", b"[]"), ("application/json", b"null"),
    ("application/json", b'{"id": "resp_1", "outp'), ("application/json", b""),
], ids=["portal", "html-as-json", "empty-object", "list", "null", "truncated", "empty"])
def test_a_200_that_holds_no_response_is_unavailable_and_stays_booked(kind: str, body: bytes):
    llm, sent = _llm(lambda r: httpx.Response(200, content=body, headers={"content-type": kind}),
                     model_fast="gpt-6-luna")
    with pytest.raises(LLMUnavailable):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert len(sent) == 1 and llm.meter.held == {}
    assert llm.meter.lines["s"].est_eur == pytest.approx(_worst_structured("gpt-6-luna"))


@pytest.mark.parametrize("count", [-1_000_000, "1000", 1000.5, float("nan"), None],
                         ids=["negative", "text", "fraction", "nan", "null"])
@pytest.mark.parametrize("name", ["input_tokens", "output_tokens"])
def test_usage_that_is_not_whole_numbers_is_booked_at_the_worst_case(name: str, count):
    """A negative count lowered what the run had spent, a text one released the reservation and then raised."""
    def handler(request: httpx.Request) -> httpx.Response:
        wire = _wire("gpt-6-luna")
        wire["usage"][name] = count
        return httpx.Response(200, content=json.dumps(wire), headers={"content-type": "application/json"})
    llm, _sent = _llm(handler, model_fast="gpt-6-luna")
    asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert llm.meter.lines["s"].est_eur == pytest.approx(_worst_structured("gpt-6-luna")) and llm.meter.held == {}


def test_tool_arguments_cut_off_in_the_agent_loop_are_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        wire = _wire(_body(request)["model"])
        wire["output"] = [{"type": "function_call", "id": "fc_1", "call_id": "c1", "name": "fetch_page",
                           "arguments": '{"url": "https://v.exa', "status": "completed"}]
        return httpx.Response(200, json=wire)
    llm, _sent = _llm(handler, model_strong="gpt-5.6-terra")
    with pytest.raises(LLMUnavailable, match="could not be read"):
        asyncio.run(llm.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[_fetch_spec()], max_rounds=2))
    assert llm.meter.total_eur > 0 and llm.meter.held == {}


# ── 2. the reservation: calls in flight together cannot jointly pass the ceiling ──────────────────────────────────


def test_the_meter_holds_a_reservation_until_it_is_replaced_or_booked():
    async def body() -> None:
        meter = Meter(budget_eur=1.0, settings=Settings())
        first = await meter.admit(0.6)
        assert meter.held_eur == pytest.approx(0.6) and meter.total_eur == 0.0 and not meter.exhausted
        second = await meter.admit(0.5)                      # 0.6 < 1.0 when it asked: admitted, and now over
        assert meter.committed_eur == pytest.approx(1.1)
        assert not meter.exhausted, "a hold is not money spent: only what is booked exhausts a budget (review I-1)"
        gone = asyncio.create_task(meter.admit(0.01))        # only holds stand in its way: it waits…
        await asyncio.sleep(0.01)
        gone.cancel()                                        # …and a cancel while it waits holds nothing
        with pytest.raises(asyncio.CancelledError):
            await gone
        assert set(meter.held) == {first, second} and meter._waiters == []          # noqa: SLF001
        third = asyncio.create_task(meter.admit(0.01))
        await asyncio.sleep(0.01)
        assert not third.done(), "waiting for a hold to settle, not refused on it"
        meter.release(first)                                 # an answer: its reservation goes, its actual is added
        meter.add("s", "gpt-6-luna", 1000, 200)
        ticket = await asyncio.wait_for(third, 1.0)          # 0.5 held and a cent booked: room again
        assert meter.held_eur == pytest.approx(0.51)
        assert meter.total_eur == pytest.approx(_eur("gpt-6-luna", 1000, 200), abs=1e-4)
        meter.book(second, "s", "gpt-6-luna", EST_IN, 8_000)     # a lost attempt: booked at the worst case it held
        assert set(meter.held) == {ticket} and meter.lines["s"].calls == 2
        meter.release(second)                                # releasing twice is harmless
        meter.release(ticket)
        meter.lines["spent"] = CostLine(seam="spent", calls=1, est_eur=1.0)
        assert meter.exhausted
        with pytest.raises(BudgetExceeded):                  # what is BOOKED reached the ceiling: refused at once
            await asyncio.wait_for(meter.admit(0.0), 1.0)
        assert meter.held == {}

    asyncio.run(body())


def test_six_calls_in_flight_together_against_a_budget_for_four_send_four():
    """Four worst cases fit a budget of three and a half: the fifth and sixth wait at the meter, unsent. Here each
    answer costs its whole worst case, so once the four settle nothing is left, and the two are refused."""
    worst = _worst_structured("gpt-6-luna")

    async def body() -> tuple[list[Any], int, int, OpenAILLM]:
        gate, reached = asyncio.Event(), []

        async def handler(request: httpx.Request) -> httpx.Response:
            reached.append(request)
            await gate.wait()
            return httpx.Response(200, json=_wire(_body(request)["model"], tokens=(EST_IN, 8_000)))
        llm, _sent = _llm(handler, budget=3.5 * worst, model_fast="gpt-6-luna")
        calls = [asyncio.create_task(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast")) for _ in range(6)]
        await until(lambda: len(reached) >= 4, "four calls admitted", 5.0)
        await asyncio.sleep(0.05)
        in_flight, finished = len(reached), sum(c.done() for c in calls)
        gate.set()
        results = await asyncio.wait_for(asyncio.gather(*calls, return_exceptions=True), 10.0)   # fail, never hang
        return results, in_flight, finished, llm

    results, in_flight, finished, llm = asyncio.run(body())
    assert (in_flight, finished) == (4, 0), "the fifth and sixth waited while four worst cases were held"
    assert sum(isinstance(r, BudgetExceeded) for r in results) == 2
    assert llm.meter.total_eur == pytest.approx(4 * worst, abs=1e-4) and llm.meter.held == {}


def test_calls_near_the_ceiling_wait_for_the_holds_in_flight_instead_of_being_refused():
    """L1 review I-1 (its probe's shape): six strong approach drafts in one gather with three and a half worst cases
    of the budget left. A worst case is about €0.15; an answer costs under a cent. Refused on the holds alone, two
    of the six were lost — and in deliver's gather one refusal loses every draft. They now wait for a hold to settle:
    all six are sent, no more than four at once, and the run stays within its budget plus one worst case."""
    worst, actual = _worst_structured("gpt-6-sol", "strong"), _eur("gpt-6-sol", 1000, 200)
    booked = 4.0 - 3.5 * worst

    async def body() -> tuple[OpenAILLM, list[dict], list[Any], int]:
        at_once, most = [0], [0]

        async def handler(request: httpx.Request) -> httpx.Response:
            at_once[0] += 1
            most[0] = max(most[0], at_once[0])
            await asyncio.sleep(0.02)
            at_once[0] -= 1
            return httpx.Response(200, json=_wire(_body(request)["model"], tokens=(1000, 200)))
        llm, sent = _llm(handler, budget=4.0, model_strong="gpt-6-sol")
        llm.meter.lines["earlier"] = CostLine(seam="earlier", calls=1, est_eur=round(booked, 5))
        drafts = asyncio.gather(*(llm.structured("approach.draft", SYS, USER, QuoteCheckOut, tier="strong")
                                  for _ in range(6)), return_exceptions=True)
        results = await asyncio.wait_for(drafts, 10.0)          # a waiter nobody wakes fails here, never hangs
        return llm, sent, results, most[0]

    llm, sent, results, most = asyncio.run(body())
    assert [r for r in results if isinstance(r, BaseException)] == []
    assert len(sent) == 6 and llm.meter.lines["approach.draft"].calls == 6 and llm.meter.held == {}
    assert most == 4, "the ceiling still decides what may be in flight together"
    assert llm.meter.total_eur == pytest.approx(booked + 6 * actual, abs=1e-3)
    assert llm.meter.total_eur <= 4.0 + worst


def test_a_call_waiting_at_the_meter_is_refused_by_a_visitors_clock_and_holds_nothing():
    """The wait for a hold to settle is bounded by a visitor's clock: past it, OutOfTime — nothing sent, nothing
    held, no waiter left behind."""
    worst = _worst_structured("gpt-6-luna")

    async def body() -> tuple[OpenAILLM, list[dict], BaseException | None]:
        reached = asyncio.Event()

        async def hold(request: httpx.Request) -> httpx.Response:
            reached.set()
            await asyncio.Event().wait()
            raise AssertionError("never answered")
        llm, sent = _llm(hold, budget=0.5 * worst, model_fast="gpt-6-luna", visitor=True, max_minutes=0.005)
        first = asyncio.create_task(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
        await asyncio.wait_for(reached.wait(), 5.0)
        second = asyncio.create_task(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
        refused = None
        try:
            await asyncio.wait_for(second, 5.0)
        except BaseException as exc:            # noqa: BLE001 — the exception IS the result under test
            refused = exc
        assert len(llm.meter.held) == 1 and llm.meter._waiters == []                # noqa: SLF001
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        return llm, sent, refused

    llm, sent, refused = asyncio.run(body())
    assert isinstance(refused, OutOfTime) and len(sent) == 1
    assert llm.meter.lines["s"].calls == 1 and llm.meter.held == {}, "the first stays booked; the second cost nothing"


def test_twelve_queued_calls_spend_no_more_than_the_budget_plus_one_worst_case():
    """REVISION 2: the check ran BEFORE the concurrency semaphore, so twelve calls queued behind six slots all passed
    it at €0 and a €0.05 budget spent €2.21. It now runs inside the slot, and reserves."""
    worst = _worst_structured("gpt-6-sol", "strong")

    async def body() -> tuple[OpenAILLM, list[dict], list[Any]]:
        async def handler(request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0.01)
            return httpx.Response(200, json=_wire(_body(request)["model"], tokens=(EST_IN, 16_000)))
        llm, sent = _llm(handler, budget=0.05, model_strong="gpt-6-sol")
        results = await asyncio.gather(*(llm.structured("s", SYS, USER, QuoteCheckOut, tier="strong")
                                         for _ in range(12)), return_exceptions=True)
        return llm, sent, results

    llm, sent, results = asyncio.run(body())
    assert worst > 0.05 and len(sent) == 1
    assert llm.meter.total_eur <= 0.05 + worst + 1e-6
    assert sum(isinstance(r, BudgetExceeded) for r in results) == 11


# ── 3. what a search costs follows the tool that ran ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("model, legacy, rate", [
    ("gpt-5.6-terra", False, USD_PER_WEB_SEARCH_CALL),                 # web_search: $10 / 1k
    ("gpt-4.1", True, USD_PER_WEB_SEARCH_PREVIEW_CALL),                # the preview tool on a non-reasoning model: $25
    ("gpt-5.4", True, USD_PER_WEB_SEARCH_CALL),                        # the preview tool on a reasoning model: $10
])
def test_a_search_is_priced_by_the_tool_that_ran_it(model: str, legacy: bool, rate: float):
    assert USD_PER_WEB_SEARCH_PREVIEW_CALL == 0.025

    def handler(request: httpx.Request) -> httpx.Response:
        tool = _body(request)["tools"][0]
        if legacy and tool["type"] == "web_search":
            return _error(400, "Invalid value: 'web_search'. Supported values are: 'web_search_preview'.",
                          code="invalid_value", param="tools[0].type")
        return httpx.Response(200, json=_wire(model, json.dumps({"candidates": []}), searches=2))
    llm, _sent = _llm(handler, model_strong=model)
    asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut, options=SearchOptions(max_tool_calls=2)))
    line = llm.meter.lines["seed.search"]
    assert (line.calls, line.searches) == (1, 2)
    assert line.est_eur == pytest.approx(_eur(model, 1000, 200, 2, search_usd=rate), abs=1e-5)


# ── 4. the request's shape, and what a rejection may drop ─────────────────────────────────────────────────────────


def test_no_request_carries_blocked_domains_and_allowed_domains_is_its_own_filter():
    """Ruling 60: the pinned SDK's ``Filters`` has ``allowed_domains`` only; the deny-list is enforced after the
    search (seed._accept, the gateway)."""
    llm, sent = _llm(lambda r: httpx.Response(200, json=_wire("gpt-5.6-terra", json.dumps({"candidates": []}))),
                     model_strong="gpt-5.6-terra")
    asyncio.run(llm.search("s", "sys", "user", CandidatesOut,
                           options=SearchOptions(country="SE", blocked_domains=["linkedin.com"])))
    asyncio.run(llm.search("s", "sys", "user", CandidatesOut,
                           options=SearchOptions(blocked_domains=["linkedin.com"], allowed_domains=["reddit.com"])))
    assert "filters" not in sent[0]["tools"][0] and "blocked_domains" not in json.dumps(sent)
    assert sent[1]["tools"][0]["filters"] == {"allowed_domains": ["reddit.com"]}


def test_a_live_shaped_400_naming_allowed_domains_degrades_only_that_feature():
    def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        if "filters" in body["tools"][0]:
            return _error(400, "Unknown parameter: 'tools[0].filters.allowed_domains'.", code="unknown_parameter",
                          param="tools[0].filters.allowed_domains")
        return httpx.Response(200, json=_wire(body["model"], json.dumps({"candidates": []}), searches=1))
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra", extra={"safety_identifier": "v" * 20})
    options = SearchOptions(country="SE", allowed_domains=["linkedin.com"], max_tool_calls=2)
    asyncio.run(llm.search("s", "sys", "user", CandidatesOut, options=options))
    assert len(sent) == 2
    assert sent[1]["tools"] == [{"type": "web_search", "search_context_size": "low",
                                 "user_location": {"type": "approximate", "country": "SE"}}]
    assert sent[1]["include"] == ["web_search_call.action.sources"] and sent[1]["max_tool_calls"] == 2
    assert sent[1]["max_output_tokens"] == MAX_OUTPUT_TOKENS["strong"] and sent[1]["safety_identifier"] == "v" * 20
    assert asyncio.run(llm.describe())["dropped_extras"] == ["filters"]


def test_a_400_that_only_mentions_a_filter_in_its_text_drops_nothing():
    """A message can quote what was sent — a page's words — so the text alone never names the feature to drop. (The
    search's two-step fallback asks once more, with every extra still on.)"""
    for param in ("input", None):
        llm, sent = _llm(lambda r: _error(400, "Invalid 'input': 'filters, allowed_domains and user_location' is "
                                               "not allowed here.", code="invalid_value", param=param),
                         model_strong="gpt-5.6-terra")
        with pytest.raises(openai.BadRequestError):
            asyncio.run(llm.search("s", "sys", "user", CandidatesOut,
                                   options=SearchOptions(country="SE", allowed_domains=["linkedin.com"])))
        assert asyncio.run(llm.describe())["dropped_extras"] == []
        assert all(b["tools"][0]["filters"] == {"allowed_domains": ["linkedin.com"]} and "user_location" in b["tools"][0]
                   for b in sent)


def test_a_400_about_a_value_it_was_sent_never_drops_the_feature_the_value_sits_in():
    """A domain too long for the filter is about what was sent: dropping the filter would silently widen the search
    to the whole web. The call ends; the search's two-step fallback is not tried for it either."""
    llm, sent = _llm(lambda r: _error(400, "Invalid 'tools[0].filters.allowed_domains[0]': string too long.",
                                      code="string_above_max_length", param="tools[0].filters.allowed_domains[0]"),
                     model_strong="gpt-5.6-terra")
    with pytest.raises(openai.BadRequestError):
        asyncio.run(llm.search("s", "sys", "user", CandidatesOut, options=SearchOptions(allowed_domains=["a" * 300])))
    assert len(sent) == 1 and asyncio.run(llm.describe())["dropped_extras"] == []


@pytest.mark.parametrize("param", ["include[0]", "reasoning.encrypted_content"])
def test_a_rejected_reasoning_include_drops_the_include_and_keeps_reasoning(param: str):
    def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        if "include" in body:
            return _error(400, "Encrypted content is not supported with this model.", code="unsupported_value",
                          param=param)
        return httpx.Response(200, json=_wire(body["model"], json.dumps({"mentions": []})))
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra")
    asyncio.run(llm.agent("strategy.market", "sys", "user", PersonMentionsOut, tools=[_fetch_spec()], max_rounds=2))
    assert sent[0]["include"] == ["reasoning.encrypted_content"] and "include" not in sent[1]
    assert sent[1]["reasoning"] == {"effort": "low"}, "the include was the problem, not reasoning"
    assert asyncio.run(llm.describe())["dropped_extras"] == ["encrypted_reasoning"]


@pytest.mark.parametrize("param", ["max_output_tokens", "safety_identifier"])
@pytest.mark.parametrize("named_by", ["param", "message"])
def test_the_output_ceiling_and_the_end_user_identifier_are_never_degraded(param: str, named_by: str):
    """``llm-08``: dropping ``max_output_tokens`` uncaps what one response can spend; dropping ``safety_identifier``
    loses the per-visitor attribution the provider acts on. A rejection of either ends the call, never the knob."""
    def handler(request: httpx.Request) -> httpx.Response:
        return _error(400, f"Unsupported parameter: '{param}'.", code="unsupported_parameter",
                      param=param if named_by == "param" else None)
    llm, sent = _llm(handler, model_fast="gpt-6-luna", extra={"safety_identifier": "v" * 20})
    with pytest.raises(openai.BadRequestError):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert len(sent) == 1 and asyncio.run(llm.describe())["dropped_extras"] == []


def test_every_degrade_step_keeps_the_output_ceiling_and_the_end_user_identifier():
    steps = [("include", "Unknown include value: 'web_search_call.action.sources'."),
             ("tools[0].user_location", "user_location is not supported with this model."),
             ("tools[0].filters.allowed_domains", "Unknown parameter: 'tools[0].filters.allowed_domains'."),
             ("max_tool_calls", "Unknown parameter: 'max_tool_calls'.")]

    def handler(request: httpx.Request) -> httpx.Response:
        if len(sent) <= len(steps):
            param, message = steps[len(sent) - 1]
            return _error(400, message, code="unknown_parameter", param=param)
        return httpx.Response(200, json=_wire(_body(request)["model"], json.dumps({"candidates": []})))
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra", extra={"safety_identifier": "v" * 20})
    options = SearchOptions(country="SE", allowed_domains=["linkedin.com"], max_tool_calls=3)
    asyncio.run(llm.search("s", "sys", "user", CandidatesOut, options=options))
    assert len(sent) == len(steps) + 1
    assert all(b["max_output_tokens"] == MAX_OUTPUT_TOKENS["strong"] and b["safety_identifier"] == "v" * 20
               for b in sent)
    assert asyncio.run(llm.describe())["dropped_extras"] == ["filters", "include_sources", "max_tool_calls",
                                                             "user_location"]


# ── 5. only a 400 about replayed state may flip the run to stored state ───────────────────────────────────────────


def _fetch_spec() -> ToolSpec:
    async def fetch_page(args: dict) -> str:
        return "a page's text"
    return ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                  "properties": {"url": {"type": "string"}}}, fetch_page)


def _agent_handler(refusal: httpx.Response) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        if body["store"] is False and isinstance(body["input"], list):
            return refusal
        resp = _wire(body["model"], json.dumps({"mentions": []}))
        if isinstance(body["input"], str):
            resp["output"] = [{"type": "function_call", "id": "fc_1", "call_id": "c1", "name": "fetch_page",
                               "arguments": json.dumps({"url": "https://v.example/org"}), "status": "completed"}]
        return httpx.Response(200, json=resp)
    return handler


@pytest.mark.parametrize("refusal", [
    # a hostile page's text tripped the provider's prompt filter: nothing about state
    _error(400, "Invalid prompt: your prompt was flagged as potentially violating our usage policy.",
           code="invalid_prompt"),
    # a replayed page is too long: about content, not state
    _error(400, "Invalid 'input[2].output': string too long.", code="string_above_max_length", param="input[2].output"),
    # no code, no param, and nothing about stored state named
    _error(400, "Invalid 'input[1]': unknown item."),
    # llm-flip-01: a message that QUOTES the refused input carries a page's words; a page cannot put the state words in
    # the provider's own opening sentence, so words past the first 160 characters decide nothing
    _error(400, "Invalid 'input[1].output': contains a string the model cannot read. " + "x" * 120
           + " ... the page said: previous_response_id `store` reasoning item"),
])
def test_a_400_that_is_not_about_replayed_state_never_flips_the_run_to_stored_state(refusal: httpx.Response):
    llm, sent = _llm(_agent_handler(refusal), model_strong="gpt-5.6-terra")
    with pytest.raises(openai.BadRequestError):
        asyncio.run(llm.agent("strategy.market", "sys", "user", PersonMentionsOut, tools=[_fetch_spec()], max_rounds=3))
    assert [b["store"] for b in sent] == [False, False] and llm._store is False    # noqa: SLF001
    assert asyncio.run(llm.describe())["dropped_extras"] == [], "and no optional extra was dropped for it"


@pytest.mark.parametrize("refusal", [
    _error(400, "Item with id 'rs_1' not found. Items are not persisted when `store` is set to false. Try again with "
                "`store` set to true, or remove this item from your input.", param="input"),
    # reasoning another deployment (or a stand-in model's predecessor) wrote: it names no parameter
    _error(400, "The encrypted content gAAA...= could not be verified. Reason: Encrypted content could not be decrypted "
                "or parsed.", code="invalid_encrypted_content"),
])
def test_a_400_about_replayed_state_still_goes_back_to_stored_state(refusal: httpx.Response):
    llm, sent = _llm(_agent_handler(refusal), model_strong="gpt-5.6-terra")
    asyncio.run(llm.agent("strategy.market", "sys", "user", PersonMentionsOut, tools=[_fetch_spec()], max_rounds=3))
    assert [b["store"] for b in sent] == [False, False, True, True] and llm._store is True    # noqa: SLF001


def _reasoning_ladder(busy: Callable[[int], httpx.Response | None], *, rounds: int = 2) -> Callable[[httpx.Request], httpx.Response]:
    """Models that think, and read only what they thought themselves. ``busy``: what the first one answers its nth
    request with, when it does not answer it."""
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        model, replayed = body["model"], body["input"] if isinstance(body["input"], list) else []
        asked.append(model)
        if model == STRONG_MODELS[0] and (refusal := busy(asked.count(model))) is not None:
            return refusal
        if {item["encrypted_content"] for item in replayed if item.get("type") == "reasoning"} - {model}:
            return _error(400, "The encrypted content could not be verified.", code="invalid_encrypted_content")
        resp = _wire(model, json.dumps({"mentions": []}))
        if (turn := sum(item.get("type") == "reasoning" for item in replayed)) < rounds:
            resp["output"] = [{"type": "reasoning", "id": f"rs_{turn}", "summary": [], "encrypted_content": model},
                              {"type": "function_call", "id": f"fc_{turn}", "call_id": f"c{turn}", "name": "fetch_page",
                               "arguments": json.dumps({"url": "https://v.example/org"}), "status": "completed"}]
        return httpx.Response(200, json=resp)
    return handler


_BUSY = _error(429, "Rate limit reached", code="rate_limit_exceeded")


@pytest.mark.parametrize("busy", [
    lambda nth: _BUSY if nth > 1 else None,                                     # from the second round on
    lambda nth: _BUSY if 1 < nth <= 2 + RETRIES else None,                      # and back before the loop is over
    lambda nth: _error(503, "The server is overloaded") if nth > 1 else None,
], ids=["busy", "busy-for-a-moment", "down"])
def test_a_model_that_is_busy_in_the_middle_of_a_loop_stores_nothing_at_the_provider(busy):
    """Its stand-in cannot read what it thought. That is no refusal by the account: the loop is the stand-in's from its
    start, and stays with it when the first one is back."""
    llm, sent = _llm(_reasoning_ladder(busy), budget=50.0)
    asyncio.run(llm.agent("strategy.market", "sys", "user", PersonMentionsOut, tools=[_fetch_spec()], max_rounds=4))
    assert not any(b["store"] for b in sent) and llm._store is False            # noqa: SLF001
    assert [b["model"] for b in sent[-3:]] == [STRONG_MODELS[1]] * 3


def test_models_that_take_turns_at_being_busy_end_the_loop_and_store_nothing():
    turns: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        if isinstance(body["input"], str):              # any model begins the loop, and is busy after that
            turns.append(body["model"])
            return _reasoning_ladder(lambda nth: None)(request)
        return _BUSY if body["model"] == turns[-1] else _error(400, "Unreadable.", code="invalid_encrypted_content")
    llm, sent = _llm(handler, budget=50.0)
    with pytest.raises(openai.BadRequestError):
        asyncio.run(llm.agent("strategy.market", "sys", "user", PersonMentionsOut, tools=[_fetch_spec()], max_rounds=4))
    assert len(turns) == len(STRONG_MODELS) and not any(b["store"] for b in sent)


def test_a_loop_begun_before_another_flipped_the_run_goes_on_with_what_it_holds():
    """Its answers so far are stored nowhere, so it cannot name one of them as the response to go on from."""
    async def scenario():
        flipped = asyncio.Event()

        async def handler(request: httpx.Request) -> httpx.Response:
            body = _body(request)
            if body.get("previous_response_id") == "resp_unstored":
                return _error(400, "Previous response with id 'resp_unstored' not found.", param="previous_response_id")
            if body["store"] is False and isinstance(body["input"], list):
                return _error(400, "Item with id 'rs_1' not found. Items are not persisted when `store` is set to false.",
                              param="input")
            begins = isinstance(body["input"], str)
            resp = _wire(body["model"], json.dumps({"mentions": []}), rid="resp_stored" if body["store"] else "resp_unstored")
            if begins:
                resp["output"] = [{"type": "function_call", "id": "fc_1", "call_id": "c1", "name": "fetch_page",
                                   "arguments": json.dumps({"url": "https://v.example/org"}), "status": "completed"}]
            return httpx.Response(200, json=resp)
        llm, sent = _llm(handler, budget=50.0)

        async def wait_for_the_flip(args: dict) -> str:
            await flipped.wait()
            return "a page's text"
        slow = _fetch_spec()
        second = asyncio.create_task(llm.agent("strategy.rivals", "sys", "user", PersonMentionsOut, max_rounds=3, tools=[
            ToolSpec(slow.name, slow.description, slow.parameters, wait_for_the_flip)]))
        await asyncio.sleep(0.05)
        await llm.agent("strategy.market", "sys", "user", PersonMentionsOut, tools=[_fetch_spec()], max_rounds=3)
        assert llm._store is True               # noqa: SLF001
        flipped.set()
        await second                            # raised: "Previous response … not found"
        assert "previous_response_id" not in sent[-1] and isinstance(sent[-1]["input"], list)
    asyncio.run(scenario())


# ── 6. stored responses are deleted; a lost background job still meters ──────────────────────────────────────────


def _background(poll: Callable[[int], dict], *, delete: Callable[[], httpx.Response] | None = None,
                created: dict | None = None):
    """A thorough search: the POST queues (or answers ``created``), each GET answers ``poll(n)``; every request is kept
    as (method, path)."""
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.method == "DELETE":
            return delete() if delete else httpx.Response(200, json={"id": "resp_bg", "object": "response",
                                                                     "deleted": True})
        if request.url.path.endswith("/cancel"):
            return httpx.Response(200, json=_wire("gpt-5.6-terra", "", status="cancelled", rid="resp_bg"))
        if request.method == "GET":
            return httpx.Response(200, json=poll(sum(1 for m, _p in seen if m == "GET")))
        body = _body(request)
        if body.get("background"):
            return httpx.Response(200, json=created or {**_wire(body["model"], "", rid="resp_bg", status="queued"),
                                                        "output": [], "usage": None})
        return httpx.Response(200, json=_wire(body["model"], json.dumps({"candidates": []})))
    llm = OpenAILLM(Settings(openai_api_key=canary_key(), model_strong="gpt-5.6-terra", model_fast="gpt-5.6-luna"),
                    budget_eur=5.0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    llm.poll_interval_s, llm.retry_backoff_s = 0.0, 0.0
    return llm, seen


def _deep(llm: OpenAILLM, max_wait_s: float = 30) -> Any:
    return llm.deep_search("seed.deep", "sys", "user", CandidatesOut, options=SearchOptions(country="SE"),
                           max_tool_calls=40, max_wait_s=max_wait_s)


def test_the_worst_case_stated_for_a_thorough_search_is_what_the_meter_holds_for_it():
    held: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        held.append(llm.meter.held_eur)
        raise httpx.ReadTimeout("no answer", request=request)
    llm, _sent = _llm(handler, budget=50.0, model_strong="gpt-6.1-sol")
    worst = llm.deep_search_worst_eur("sys", "user", max_tool_calls=40)
    with pytest.raises(openai.APITimeoutError):
        asyncio.run(_deep(llm))
    assert held == [pytest.approx(worst)] and worst > 2.0


def test_a_thorough_search_deletes_its_stored_response_once_it_is_read():
    llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "notes", rid="resp_bg", searches=3,
                                            status="completed" if n >= 2 else "in_progress"))
    asyncio.run(_deep(llm))
    assert ("DELETE", "/v1/responses/resp_bg") in seen
    assert seen.index(("DELETE", "/v1/responses/resp_bg")) > max(i for i, (m, _p) in enumerate(seen) if m == "GET")
    assert ("POST", "/v1/responses/resp_bg/cancel") not in seen, "a finished job has nothing to cancel"
    line = llm.meter.lines["seed.deep"]
    assert (line.calls, line.output_tokens, line.searches) == (1, 200, 3), "settled at what it really cost"
    assert llm.meter.held == {}


def test_a_thorough_search_that_answers_its_post_complete_is_still_deleted():
    """L1 review M-2: a background request that came back already ended was metered but never deleted — sent with
    ``store=True`` all the same."""
    llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "notes", rid="resp_bg"),
                            created=_wire("gpt-5.6-terra", "notes", rid="resp_bg", searches=3))
    asyncio.run(_deep(llm))
    assert ("DELETE", "/v1/responses/resp_bg") in seen
    assert not any(m == "GET" for m, _p in seen) and ("POST", "/v1/responses/resp_bg/cancel") not in seen
    line = llm.meter.lines["seed.deep"]
    assert (line.calls, line.output_tokens, line.searches) == (1, 200, 3) and llm.meter.held == {}


def test_a_thorough_search_that_answers_its_post_failed_is_charged_its_worst_case_and_deleted():
    llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "", rid="resp_bg"),
                            created=_wire("gpt-5.6-terra", "", rid="resp_bg", status="failed"))
    with pytest.raises(LLMUnavailable, match="ended as 'failed'"):
        asyncio.run(_deep(llm))
    assert ("DELETE", "/v1/responses/resp_bg") in seen and not any(m == "GET" for m, _p in seen)
    assert llm.meter.lines["seed.deep"].output_tokens == MAX_OUTPUT_TOKENS["background"] and llm.meter.held == {}


@pytest.mark.parametrize(("lost", "posts"), [("read", 1), ("500", 1), ("connect", RETRIES + 1), ("429", RETRIES + 1)])
def test_a_background_job_is_asked_for_again_only_where_none_can_have_been_made(lost: str, posts: int):
    """A lost answer to the POST that creates a job was retried: up to four jobs ran and were billed, three of them
    with no id to cancel or delete them by."""
    def handler(request: httpx.Request) -> httpx.Response:
        if lost == "read":
            raise httpx.ReadTimeout("no answer", request=request)
        if lost == "connect":
            raise httpx.ConnectError("no route", request=request)
        return _error(int(lost), "no", code="rate_limit_exceeded" if lost == "429" else "server_error")
    llm, sent = _llm(handler, budget=50.0, model_strong="gpt-5.6-terra")
    with pytest.raises(openai.APIError):
        asyncio.run(_deep(llm))
    assert [b["background"] for b in sent] == [True] * posts and llm.meter.held == {}


def test_a_two_step_search_stores_nothing_so_deletes_nothing():
    """Only the thorough search's background request is stored: the two-step fallback of an ordinary search is not,
    and has nothing to delete."""
    seen: list[tuple[str, str]] = []
    structured = json.dumps({"candidates": []})

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        body = _body(request)
        tools, schema = bool(body.get("tools")), body.get("text", {}).get("format", {}).get("type") == "json_schema"
        if tools and schema:
            return _error(400, "Structured outputs are not supported with this tool.")
        return httpx.Response(200, json=_wire(body["model"], "notes" if tools else structured))
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra", model_fast="gpt-5.6-luna")
    asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut))
    assert [m for m, _p in seen] == ["POST", "POST", "POST"] and all(b["store"] is False for b in sent)
    assert llm.meter.held == {}


def test_a_thorough_search_past_its_deadline_is_cancelled_deleted_and_charged_its_worst_case():
    llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "", rid="resp_bg", status="in_progress"))
    with pytest.raises(LLMUnavailable, match="did not finish"):
        asyncio.run(_deep(llm, max_wait_s=0.001))
    assert ("POST", "/v1/responses/resp_bg/cancel") in seen and ("DELETE", "/v1/responses/resp_bg") in seen
    line = llm.meter.lines["seed.deep"]
    assert line.output_tokens == MAX_OUTPUT_TOKENS["background"] and line.searches == 40
    assert llm.meter.held == {}


@pytest.mark.parametrize("status", ["failed", "cancelled"])
def test_a_background_job_that_ends_badly_still_meters_and_is_deleted(status: str):
    """REVISION 3: on failed / incomplete the usage was never recorded at all."""
    llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "", rid="resp_bg", status=status))
    with pytest.raises(LLMUnavailable, match=f"ended as '{status}'"):
        asyncio.run(_deep(llm))
    assert llm.meter.lines["seed.deep"].output_tokens == MAX_OUTPUT_TOKENS["background"]
    assert ("DELETE", "/v1/responses/resp_bg") in seen and llm.meter.held == {}


def test_a_poll_answered_by_something_else_is_unavailable_and_the_job_cancelled_and_deleted():
    llm, seen = _background(lambda n: {})
    with pytest.raises(LLMUnavailable, match="not a model response"):
        asyncio.run(_deep(llm))
    assert ("POST", "/v1/responses/resp_bg/cancel") in seen and ("DELETE", "/v1/responses/resp_bg") in seen
    assert llm.meter.lines["seed.deep"].output_tokens == MAX_OUTPUT_TOKENS["background"] and llm.meter.held == {}


def test_an_incomplete_background_job_is_metered_at_what_it_reported():
    llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "", rid="resp_bg", status="incomplete",
                                            tokens=(50_000, 64_000)))
    with pytest.raises(LLMUnavailable, match="ended as 'incomplete'"):
        asyncio.run(_deep(llm))
    line = llm.meter.lines["seed.deep"]
    assert (line.input_tokens, line.output_tokens) == (50_000, 64_000) and ("DELETE", "/v1/responses/resp_bg") in seen


def test_a_cancelled_thorough_search_cancels_and_deletes_its_job_and_keeps_its_reservation_booked():
    async def body() -> tuple[OpenAILLM, list[tuple[str, str]]]:
        llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "", rid="resp_bg", status="in_progress"))
        llm.poll_interval_s = 0.01
        task = asyncio.create_task(_deep(llm))
        await until(lambda: any(m == "GET" for m, _p in seen), "the first poll", 5.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return llm, seen

    llm, seen = asyncio.run(body())
    assert ("POST", "/v1/responses/resp_bg/cancel") in seen and ("DELETE", "/v1/responses/resp_bg") in seen
    assert llm.meter.lines["seed.deep"].output_tokens == MAX_OUTPUT_TOKENS["background"] and llm.meter.held == {}


def test_a_stored_response_that_cannot_be_deleted_is_logged_by_its_type_only(caplog):
    canary = "proj_" + "C4n4ry" * 3
    llm, seen = _background(lambda n: _wire("gpt-5.6-terra", "notes", rid="resp_bg"),
                            delete=lambda: _error(500, f"internal error for {canary}", code="server_error"))
    with caplog.at_level(logging.INFO, logger="phiuto.llm"):
        out, _hits = asyncio.run(_deep(llm))
    assert out.candidates == [] and ("DELETE", "/v1/responses/resp_bg") in seen, "best effort: the search is kept"
    assert "InternalServerError" in caplog.text and canary not in caplog.text


# ── 7. a visitor's call gets no more time than the run has left ───────────────────────────────────────────────────


def _timeouts(**settings: Any) -> tuple[OpenAILLM, list[float]]:
    read: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        read.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json=_wire(_body(request)["model"]))
    llm, _sent = _llm(handler, model_fast="gpt-6-luna", **settings)
    return llm, read


def test_a_visitors_call_is_given_no_more_time_than_the_run_has_left():
    visitor, read = _timeouts(visitor=True, max_minutes=0.5)
    asyncio.run(visitor.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert 20 < read[0] <= 30
    local, read_local = _timeouts(max_minutes=0.5)
    asyncio.run(local.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert read_local == [180.0], "local and hosted runs keep the client's own time-out"


def test_a_visitors_call_with_no_time_left_is_refused_before_it_is_sent():
    llm, read = _timeouts(visitor=True, max_minutes=0.0005)          # 30 ms
    time.sleep(0.05)
    with pytest.raises(OutOfTime):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert read == [] and llm.meter.lines == {} and llm.meter.held == {}
    assert issubclass(OutOfTime, BudgetExceeded), "every seam already stops on BudgetExceeded"


class _ClockedOut(OfflineLLM):
    """The fixture model with a visitor's model clock that has run out (``expired``): every call is refused with
    OutOfTime before it is sent, as OpenAILLM refuses one — while the run's own clock still has minutes left."""

    expired = False

    def _clock(self) -> None:
        if self.expired:
            raise OutOfTime("the run's time limit was reached")

    async def structured(self, seam: str, *args: Any, **kwargs: Any) -> Any:
        self._clock()
        return await super().structured(seam, *args, **kwargs)

    async def search(self, seam: str, *args: Any, **kwargs: Any) -> Any:
        self._clock()
        return await super().search(seam, *args, **kwargs)

    async def agent(self, seam: str, *args: Any, **kwargs: Any) -> Any:
        self._clock()
        return await super().agent(seam, *args, **kwargs)


@pytest.mark.full_spine
def test_a_visitors_scout_cut_by_its_model_clock_mid_wave_ends_at_its_time_limit(tmp_path, monkeypatch):
    """L1 review I-2: a visitor's model clock runs out a moment before the run's own, so a scout cut by time mid-wave
    meets OutOfTime — a kind of BudgetExceeded, which the wave read as money: "Stopped at this scout's limit." It
    ends at its TIME limit, and the companies it cut say so."""
    from phiuto import engine as engine_module

    real = engine_module.find_signals

    async def then_the_clock_runs_out(ctx: Any, *args: Any, **kwargs: Any) -> Any:
        found = await real(ctx, *args, **kwargs)
        ctx.llm.expired = True
        return found

    monkeypatch.setattr(engine_module, "make_llm", _ClockedOut)
    monkeypatch.setattr(engine_module, "find_signals", then_the_clock_runs_out)
    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, people=False, visitor=True)
    run = asyncio.run(_run(settings, Store(settings.db_path), RunOptions(n_leads=6)))
    assert run["status"] == "done", run.get("error")
    assert run["_llm"].expired and not run["_llm"].meter.exhausted
    result = RunResult.model_validate(run["result"])
    assert result.gap_report.termination == "wall_clock_ceiling"
    assert "Stopped at this scout's time limit." in result.gap_report.narrative
    reasons = [r.reason for r in result.rejected]
    assert "Not finished — this scout's time limit was reached mid-way." in reasons
    assert not any("this scout's limit" in reason for reason in reasons), "nothing reads as the scout's money"
    drafting = [e["message"] for e in run["events"] if "while drafting approaches" in e["message"]]
    assert drafting and all(m.startswith("This scout's time limit was reached") for m in drafting)


# ── 8. the errors that end a run are marked fatal; the text is class and status only ─────────────────────────────


@pytest.mark.parametrize("response, fatal, raised, attempts", [
    (_error(401, "Incorrect API key provided", code="invalid_api_key"), True, LLMFatal, 1),
    (_error(403, "You are not allowed to use this project.", code="permission_denied"), True, LLMFatal, 1),
    (_error(403, "Project proj_x does not have access to model gpt-6-luna", code="model_not_found"), True, LLMFatal, 1),
    (_error(429, "You exceeded your current quota, please check your plan and billing details.",
            code="insufficient_quota"), True, LLMFatal, 1),
    (_error(429, "Rate limit reached for requests", code="rate_limit_exceeded"), False, openai.RateLimitError,
     RETRIES + 1),
    (_error(500, "The server had an error", code="server_error"), False, openai.InternalServerError, RETRIES + 1),
])
def test_the_errors_that_end_a_run_are_fatal_and_the_passing_ones_are_not(response: httpx.Response, fatal: bool,
                                                                          raised: type, attempts: int):
    llm, sent = _llm(lambda r: response, model_fast="gpt-6-luna")
    with pytest.raises(raised) as caught:
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    assert getattr(caught.value, "fatal", False) is fatal and len(sent) == attempts
    if isinstance(caught.value, LLMUnavailable):                   # our words: never the provider's (Ruling 30)
        assert not re.search(r"proj_x|exceeded|billing|Incorrect|not allowed", str(caught.value)), caught.value


def test_a_quota_refusal_reads_as_no_credit_to_the_classifier():
    """The run's stored error is classified for the operator (keycheck, ``error_help``) — by our words, not theirs."""
    from phiuto.keycheck import explain_openai_error

    llm, _sent = _llm(lambda r: _error(429, "You exceeded your current quota.", code="insufficient_quota"))
    with pytest.raises(LLMFatal) as caught:
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut))
    assert explain_openai_error(caught.value)[0] == "no_credit"              # the exception, as server.py hands it over
    assert explain_openai_error(str(caught.value))[0] == "no_credit"         # the text a failed run keeps (engine.py)


def test_a_fatal_error_is_an_unavailable_one_and_never_a_budget_stop():
    assert issubclass(LLMFatal, LLMUnavailable) and not issubclass(LLMFatal, BudgetExceeded)
    assert LLMUnavailable("x").fatal is False and LLMFatal("x").fatal is True


def test_the_key_rejection_keeps_the_words_keycheck_reads():
    llm, _sent = _llm(lambda r: _error(401, "Incorrect API key provided", code="invalid_api_key"))
    with pytest.raises(LLMFatal, match=re.escape("OpenAI rejected the API key (401).")):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut))


def test_no_unavailable_error_this_module_raises_quotes_an_exception():
    """Ruling 30: an API failure is kept as its class and HTTP status (``_failure``), never its text."""
    source = Path(llm_module.__file__).read_text(encoding="utf-8")
    raises = re.findall(r"raise (?:LLMUnavailable|LLMFatal)\((.*?)\)(?: from \w+)?\n", source, flags=re.S)
    assert len(raises) >= 6
    for args in raises:            # a count (exc.error_count()) and a status are numbers, not the provider's words
        assert not re.search(r"\{(?:exc|error|last_error|e)\b(?!\.status_code|\.error_count\(\))|str\(exc"
                             r"|exc\.message|\.body", args), args


# ── 9. prices: known families, dated snapshots, and an unknown model never priced as a cheaper one ────────────────


@pytest.mark.parametrize("model, price", [
    ("gpt-6-sol", (2.0, 0.2, 10.0)), ("gpt-6-sol-2026-09-22", (2.0, 0.2, 10.0)),
    ("gpt-6-luna", (0.1, 0.01, 0.5)), ("gpt-4o-mini", (0.15, 0.075, 0.6)), ("gpt-4o-mini-2024-07-18", (0.15, 0.075, 0.6)),
    ("gpt-4.1-nano", (0.1, 0.025, 0.4)), ("o3", (2.0, 0.5, 8.0)), ("o3-2025-04-16", (2.0, 0.5, 8.0)),
    ("o4-mini", (1.1, 0.275, 4.4)), ("text-embedding-3-small", (0.02, 0.02, 0.0)),
    ("gpt-5.6-terra-2026-08-01", (2.0, 0.2, 12.0)), ("gpt-5.4-mini", (0.75, 0.075, 4.5)),
    ("gpt-5.6", (4.0, 0.4, 20.0)),
    # unknown: never a known family's cheaper row
    ("gpt-5.7", UNKNOWN_MODEL_PRICE_USD), ("gpt-5.6-terra-preview", UNKNOWN_MODEL_PRICE_USD),
    ("gpt-6-sol-mini", UNKNOWN_MODEL_PRICE_USD), ("gpt-6", UNKNOWN_MODEL_PRICE_USD),
    ("gpt-6-sol-pro", UNKNOWN_PRO_PRICE_USD), ("gpt-5.4-pro-2026-03-05", (30.0, 30.0, 180.0)),
])
def test_price_for_matches_known_families_and_their_dated_snapshots_only(model: str, price: tuple):
    assert price_for(model) == price


def test_an_unknown_model_is_priced_at_the_dearest_row_that_is_not_pro():
    rows = [row for name, row in PRICES_USD.items() if "-pro" not in name]
    assert UNKNOWN_MODEL_PRICE_USD == max(rows, key=lambda row: (row[2], row[0]))


def test_the_ladders_start_at_gpt_6_and_never_fall_to_a_retiring_model():
    assert STRONG_MODELS[:2] == ["gpt-6.1-sol", "gpt-6-sol"] and FAST_MODELS[0] == "gpt-6-luna"
    retired = {"o4-mini", "gpt-4.1-nano", "gpt-5", "gpt-5-mini", "gpt-4.1", "gpt-4.1-mini", "gpt-5.1"}
    assert not retired & set(STRONG_MODELS + FAST_MODELS), "shut down, or with a shutdown date already set"
    assert all(model in PRICES_USD for model in STRONG_MODELS + FAST_MODELS), "every model the ladder tries is priced"


# ── 10. the service tier the provider used ─────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("tier, factor", [("priority", 2.5), ("fast", 2.5), ("flex", 0.5), ("default", 1.0),
                                          ("auto", 1.0), (None, 1.0), ("ultrafast", 6.0), ("scale", 6.0),
                                          ("turbo", 6.0)])
def test_the_service_tier_that_answered_scales_the_tokens_it_billed(tier: str | None, factor: float):
    llm, _sent = _llm(lambda r: httpx.Response(200, json=_wire("gpt-5.6-terra", json.dumps({"candidates": []}),
                                                                searches=1, service_tier=tier)),
                      model_strong="gpt-5.6-terra")
    asyncio.run(llm.search("s", "sys", "user", CandidatesOut))
    line = llm.meter.lines["s"]
    # tokens scale with the tier; the search fee does not (pricing page, 2026-09-29). est_eur keeps five decimals.
    assert line.est_eur == pytest.approx(_eur("gpt-5.6-terra", 1000, 200, 1, factor=factor), abs=1e-5)
    assert llm.meter.by_scope[""]["s"] == pytest.approx(_eur("gpt-5.6-terra", 1000, 200, 1, factor=factor), abs=1e-12)
    assert line.service_tier == (tier or "")


def test_a_priority_answer_makes_the_next_worst_case_priority_too():
    def handler(request: httpx.Request) -> httpx.Response:
        if len(sent) == 1:
            return httpx.Response(200, json=_wire(_body(request)["model"], service_tier="priority"))
        raise httpx.ReadTimeout("no answer", request=request)
    llm, sent = _llm(handler, model_fast="gpt-6-luna")
    asyncio.run(llm.structured("a", SYS, USER, QuoteCheckOut, tier="fast"))
    with pytest.raises(openai.APITimeoutError):
        asyncio.run(llm.structured("b", SYS, USER, QuoteCheckOut, tier="fast"))
    assert llm.meter.lines["b"].est_eur == pytest.approx(                  # two bookings, each kept to 5 decimals
        2 * _eur("gpt-6-luna", EST_IN, 8_000, factor=2.5), abs=5e-5)


# ── 11. llm.soft: the one soft-fail rule ──────────────────────────────────────────────────────────────────────────


class _Said:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict]] = []

    def emit(self, kind: str, message: str, **data: Any) -> None:
        self.events.append((kind, message, data))


def _raising(exc: BaseException) -> Callable[[], Any]:
    async def call() -> Any:
        raise exc
    return call


def test_soft_returns_the_default_after_saying_exactly_what_the_block_said():
    ctx = _Said()
    got = asyncio.run(soft(ctx, "A seed search failed and was skipped: {kind}", _raising(ValueError("a name")), [],
                           angle="industry"))
    assert got == [] and ctx.events == [("warn", "A seed search failed and was skipped: ValueError",
                                         {"angle": "industry"})]
    assert asyncio.run(soft(ctx, "", _raising(RuntimeError()), None)) is None and len(ctx.events) == 1

    async def fine() -> str:
        return "answer"
    assert asyncio.run(soft(ctx, "unused {kind}", fine, "default")) == "answer" and len(ctx.events) == 1


def test_soft_never_swallows_a_fatal_error_and_stops_on_budget_as_asked():
    ctx = _Said()
    with pytest.raises(LLMFatal):
        asyncio.run(soft(ctx, "x {kind}", _raising(LLMFatal("OpenAI rejected the API key (401).")), None,
                         on_budget="default"))
    with pytest.raises(BudgetExceeded):
        asyncio.run(soft(ctx, "x {kind}", _raising(BudgetExceeded("spent")), None))
    assert asyncio.run(soft(ctx, "x {kind}", _raising(OutOfTime("late")), "d", on_budget="default")) == "d"
    assert ctx.events == [], "a stop is not a failure: nothing is said"
    assert asyncio.run(soft(ctx, "x {kind}", _raising(LLMUnavailable("cut off")), "d")) == "d"
    assert ctx.events == [("warn", "x LLMUnavailable", {})]


def _patched_draft(monkeypatch, exc: BaseException) -> None:
    from phiuto.offline import OfflineLLM
    real = OfflineLLM.structured

    async def structured(self, seam: str, *args: Any, **kwargs: Any) -> Any:
        if seam == "approach.draft":
            raise exc
        return await real(self, seam, *args, **kwargs)
    monkeypatch.setattr(OfflineLLM, "structured", structured)


def test_a_seam_that_fails_ordinarily_still_says_the_same_words(settings, store, monkeypatch):
    _patched_draft(monkeypatch, ValueError("a page's words"))
    run = asyncio.run(_run(settings, store, RunOptions(n_leads=2)))
    assert run["status"] == "done"
    assert "Approach draft failed for one lead: ValueError" in [e["message"] for e in run["events"] if e["kind"] == "warn"]


def test_a_fatal_provider_error_in_a_soft_seam_ends_the_run_failed_not_done(settings, store, monkeypatch):
    _patched_draft(monkeypatch, LLMFatal("OpenAI rejected the API key (401)."))
    run = asyncio.run(_run(settings, store, RunOptions(n_leads=2)))
    assert run["status"] == "failed" and run["error"] == "OpenAI rejected the API key (401)."
    assert not any(e["message"].startswith("Approach draft failed") for e in run["events"])


# ── 12. REVISION 7: an owner delete is not a free, attacker-timed cancel ──────────────────────────────────────────


class _InFlightEngine:
    """A scout whose one provider call never answers — the REAL OpenAILLM and Meter, a transport that holds the
    request open — so a delete lands while ``responses.parse`` is in flight."""

    def __init__(self, settings: Settings, store: Store) -> None:
        self.s, self.store, self.handles = settings, store, {}
        self.reached = asyncio.Event()

        async def hold(request: httpx.Request) -> httpx.Response:
            self.reached.set()
            await asyncio.Event().wait()
            raise AssertionError("never answered")
        self.llm = OpenAILLM(dataclasses.replace(settings, openai_api_key=canary_key()), settings.budget_eur,
                             http_client=httpx.AsyncClient(transport=httpx.MockTransport(hold)))

    def start(self, website: str, options: RunOptions) -> str:
        run_id = uuid.uuid4().hex[:12]
        self.store.create_run(run_id, website, options.model_dump())
        call = self.llm.structured("company.assess", SYS, USER, QuoteCheckOut, tier="strong")
        handle = RunHandle(run_id=run_id, task=asyncio.create_task(call))
        handle.ctx = SimpleNamespace(llm=self.llm)
        self.handles[run_id] = handle
        return run_id

    def cancel(self, run_id: str) -> bool:
        return self.handles[run_id].task.cancel()


def test_a_delete_during_an_in_flight_call_leaves_its_worst_case_booked(settings):
    budget = tenancy._run_budget(settings, public_config())                  # noqa: SLF001
    worst = _eur(STRONG_MODELS[0], EST_IN, MAX_OUTPUT_TOKENS["strong"])
    built: list[_InFlightEngine] = []

    def factory(s: Settings, store: Store) -> _InFlightEngine:
        built.append(_InFlightEngine(s, store))
        return built[-1]

    async def body() -> None:
        # one visitor's share of the day fits exactly one scout: any cost the deleted one leaves keeps them out
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=4 * budget, max_visitor_share=0.25),
                                    engine_factory=factory)
        scout = runs.start_public(SITE, client_ip=VISITOR)
        await asyncio.wait_for(built[0].reached.wait(), 5.0)
        assert built[0].llm.meter.held_eur == pytest.approx(worst, abs=1e-4), "held while in flight"
        assert await runs.delete_public_run(scout.token, scout.delete_token) is True
        assert built[0].llm.meter.total_eur == pytest.approx(worst, abs=1e-4) and built[0].llm.meter.held == {}
        assert control.spend_today() == pytest.approx(worst * tenancy.SETTLE_SAFETY, abs=1e-3)
        assert runs.admission_state_for(VISITOR) == (False, "visitor_share"), "not re-admitted for free"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_cancelled_search_keeps_its_reservation_booked():
    async def body() -> OpenAILLM:
        reached = asyncio.Event()

        async def hold(request: httpx.Request) -> httpx.Response:
            reached.set()
            await asyncio.Event().wait()
            raise AssertionError("never answered")
        llm, _sent = _llm(hold, model_strong="gpt-5.6-terra")
        task = asyncio.create_task(llm.search("seed.search", SYS, USER, CandidatesOut,
                                              options=SearchOptions(max_tool_calls=4)))
        await asyncio.wait_for(reached.wait(), 5.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return llm

    llm = asyncio.run(body())
    line = llm.meter.lines["seed.search"]
    assert (line.calls, line.searches, line.output_tokens) == (1, 4, MAX_OUTPUT_TOKENS["strong"])
    assert line.input_tokens == EST_IN + 4 * SEARCH_CONTENT_TOKENS_EST and llm.meter.held == {}
    assert line.est_eur == pytest.approx(
        _eur("gpt-5.6-terra", EST_IN + 4 * SEARCH_CONTENT_TOKENS_EST, MAX_OUTPUT_TOKENS["strong"], 4), abs=1e-5)


def test_a_pdf_transcription_is_priced_at_the_dearest_fast_model_it_may_land_on():
    """L1 review M-6: the ladder now starts at gpt-6-luna, and an account without it falls through to a dearer
    model — so the worst case the transcription share is checked against is the dearest rung, unless one is pinned."""
    data = b"%PDF-1.4\n" + b"x" * 300_000
    tokens_in = documents.pdf_input_tokens(data)
    rung = {m: Meter.cost_eur(m, tokens_in, documents.TRANSCRIPT_MAX_OUTPUT_TOKENS) for m in FAST_MODELS}
    ladder = worst_case_transcription_eur(SimpleNamespace(s=Settings()), data)
    assert ladder == pytest.approx(max(rung.values()), abs=1e-4) and ladder > rung[FAST_MODELS[0]]
    pinned = worst_case_transcription_eur(SimpleNamespace(s=Settings(model_fast="gpt-6-luna")), data)
    assert pinned == pytest.approx(rung["gpt-6-luna"], abs=1e-4)


def test_a_completed_call_meters_exactly_what_it_metered_before():
    llm, _sent = _llm(lambda r: httpx.Response(200, json=_wire("gpt-5.6-terra", json.dumps({"candidates": []}),
                                                                searches=2)), model_strong="gpt-5.6-terra")
    asyncio.run(llm.search("s", "sys", "user", CandidatesOut, options=SearchOptions(max_tool_calls=6)))
    line = llm.meter.lines["s"]
    assert (line.calls, line.input_tokens, line.output_tokens, line.searches) == (1, 1000, 200, 2)
    assert line.est_eur == pytest.approx(((1000 * 2.0 + 200 * 12.0) / 1e6 + 2 * 0.010) * 0.92, abs=1e-9)
    assert llm.meter.held == {}


def test_only_the_accounts_own_refusals_feed_the_provider_breaker():
    """C1-02: a refused key and an empty account count; a content error and a rate limit do not; an answer clears it."""
    from phiuto.llm import PROVIDER_HEALTH

    llm, _sent = _llm(lambda r: _error(401, "Incorrect API key provided", code="invalid_api_key"))
    with pytest.raises(LLMFatal):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut))
    assert PROVIDER_HEALTH.faults == 1
    PROVIDER_HEALTH.last_fault -= PROVIDER_HEALTH.DEBOUNCE_S + 1        # the next scout, not the same incident
    llm, _sent = _llm(lambda r: _error(429, "You exceeded your current quota.", code="insufficient_quota"))
    with pytest.raises(LLMFatal):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut))
    assert PROVIDER_HEALTH.faults == 2 and PROVIDER_HEALTH.down()
    llm, _sent = _llm(lambda r: _error(400, "Invalid prompt: flagged.", code="invalid_prompt"))
    with pytest.raises(openai.BadRequestError):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut))
    assert PROVIDER_HEALTH.faults == 2                     # a page's content error is not the account's fault


@pytest.mark.parametrize("body", [
    {"type": "insufficient_quota", "code": "credit_balance_exhausted"},            # OpenAI's current wording
    {"type": "insufficient_quota", "code": "project_spend_limit_exceeded"},
    {"type": "insufficient_quota", "code": "organization_spend_limit_exceeded"},
    {"type": "usage_limit", "code": "organization_usage_limit_exceeded"},
    {"type": "insufficient_quota", "code": "something_new"},                         # the type alone still says money
    {"type": "insufficient_quota", "code": "insufficient_quota"},                    # the legacy pair
])
def test_every_way_openai_says_the_account_is_out_of_money_is_one_attempt_fatal_and_the_accounts_fault(body):
    """A peer's report (2026-10-06): only ``code == insufficient_quota`` was recognised, so the newer codes got four
    attempts per call and a plain RateLimitError, every seam failed soft and a run ended "done" with nothing."""
    from phiuto.keycheck import explain_openai_error
    from phiuto.llm import PROVIDER_HEALTH

    attempts: list[int] = []

    def handler(request):
        attempts.append(1)
        return httpx.Response(429, json={"error": {"message": "You exceeded your current quota.", **body, "param": None}})

    llm, _sent = _llm(handler)
    with pytest.raises(LLMFatal) as caught:
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut))
    assert len(attempts) == 1, "money is not retried"
    assert PROVIDER_HEALTH.faults == 1
    assert explain_openai_error(str(caught.value))[0] == "no_credit"


def test_a_plain_rate_limit_is_still_retried_and_is_not_the_accounts_fault():
    from phiuto.llm import PROVIDER_HEALTH

    attempts: list[int] = []

    def handler(request):
        attempts.append(1)
        return httpx.Response(429, headers={"retry-after-ms": "1"},
                              json={"error": {"message": "Rate limit reached", "type": "requests", "code": "rate_limit_exceeded"}})

    llm, _sent = _llm(handler)
    with pytest.raises(openai.RateLimitError):
        asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut))
    assert len(attempts) > 1 and PROVIDER_HEALTH.faults == 0


# ── 12. the meter against a provider's own bill, over random schedules of faults and cancels ──────────────────────


class _Billing:
    """A stand-in provider that keeps its own bill, by its own rules: a request never sent and a 4xx are free; a 5xx,
    a lost or unreadable answer and a request cancelled mid-flight are billed some share of what it could have cost; an
    answer its usage and its searches."""

    KINDS = {"ok": 60, "cut": 4, "nousage": 3, "failed": 3, "500": 6, "429": 10, "connect": 3, "timeout": 6,
             "reset": 3, "hang": 2, "html": 2}

    def __init__(self, seed: int) -> None:
        self.rng, self.bill, self.jobs = random.Random(seed), 0.0, {}

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":                                 # the poll of a background job
            return httpx.Response(200, json=self.jobs[request.url.path.rsplit("/", 1)[-1]])
        if request.method == "DELETE" or request.url.path.endswith("/cancel"):
            return httpx.Response(200, json={"id": "x", "object": "response"})
        rng, body = self.rng, _body(request)
        kind = rng.choices(list(self.KINDS), list(self.KINDS.values()))[0]
        model, cap = body["model"], body["max_output_tokens"]
        searching = any(t["type"].startswith("web_search") for t in body.get("tools") or [])
        searches = rng.randint(0, body.get("max_tool_calls") or 10) if searching else 0
        tokens_in = (len(body["instructions"]) + len(json.dumps(body["input"]))) // 4 + searches * 5_000
        share = Meter.cost_eur(model, tokens_in, cap, searches) * rng.random()
        await asyncio.sleep(rng.random() * 0.002)
        if kind == "connect":
            raise httpx.ConnectError("no route", request=request)
        if kind == "429":
            return _limited()
        if kind in ("500", "timeout", "reset", "hang", "html"):
            self.bill += share
            if kind == "500":
                return _error(500, "boom", code="server_error")
            if kind == "html":
                return httpx.Response(200, text="<html></html>")
            if kind == "hang":
                await asyncio.sleep(3600)                           # only the schedule's cancel ends it
            raise (httpx.ReadTimeout if kind == "timeout" else httpx.ReadError)("lost", request=request)
        used = cap if kind == "cut" else rng.randint(10, 3000)
        self.bill += Meter.cost_eur(model, tokens_in, used, searches)
        answer = json.dumps({"candidates": []} if searching else json.loads(NO))
        wire = _wire(model, answer, tokens=(tokens_in, used), searches=searches, rid=f"resp_{len(self.jobs)}",
                     status={"cut": "incomplete", "failed": "failed"}.get(kind, "completed"))
        if kind in ("nousage", "failed"):
            wire["usage"] = None
        if body.get("background"):
            self.jobs[wire["id"]] = wire
            return httpx.Response(200, json={**wire, "status": "queued", "usage": None, "output": []})
        return httpx.Response(200, json=wire)


async def _schedule(seed: int, budget: float) -> tuple[OpenAILLM, _Billing]:
    rng, provider = random.Random(seed), _Billing(seed + 1)
    llm, _sent = _llm(provider, budget=budget, llm_concurrency=4)
    llm.poll_interval_s = 0.0

    async def call(shape: str) -> None:
        if shape == "search":
            await llm.search("seed.search", "s" * 800, "u" * 800, CandidatesOut,
                             options=SearchOptions(max_tool_calls=rng.choice([None, 2, 6])))
        elif shape == "agent":
            await llm.agent("people.explore", "s" * 800, "u" * 800, CandidatesOut, tools=[_fetch_spec()], max_rounds=2)
        elif shape == "deep":
            await llm.deep_search("seed.deep", "s" * 800, "u" * 800, CandidatesOut, max_wait_s=5)
        else:
            await llm.structured("s", "s" * rng.randint(10, 4000), "u" * rng.randint(10, 20_000), QuoteCheckOut,
                                 tier=shape)
    shapes = ["fast", "strong", "search", "agent", "deep"]
    tasks = [asyncio.create_task(call(rng.choice(shapes))) for _ in range(rng.randint(2, 10))]
    await asyncio.wait(tasks, timeout=0.05 if seed % 3 else 0.01)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await llm.aclose()
    return llm, provider


def test_over_random_faults_and_cancels_the_meter_never_counts_less_than_was_billed():
    for seed in range(60):
        llm, provider = asyncio.run(_schedule(seed, [0.3, 1.0, 50.0][seed % 3]))
        assert not llm.meter.held, seed
        assert llm.meter.total_eur >= provider.bill - 1e-3, (seed, llm.meter.total_eur, provider.bill)
