"""Every attempt at the provider is timed and its ending named (``Meter.calls`` → ``RunResult.call_stats`` → the live-run
report): per-call latency and refusal rate, the gap docs/LIVE-RUN-RUNBOOK.md named.

The real SDK over a fake HTTP layer, the pattern of tests/test_llm_hardening.py. What is proven here:

* an answer is timed and ends ``ok``, ``refused``, ``incomplete:<reason>`` or ``unparsed``; an attempt with no answer ends
  ``rate_limited``, ``server_error``, ``rejected``, ``timeout`` or ``connection`` — each attempt of a retry is its own;
* a call refused before any work is an attempt and NOT a cost line (a cost line is where something was, or may have been,
  billed — tests/test_llm_hardening.py holds that one);
* the clock runs at the provider, not at the semaphore or the meter;
* a background job is recorded when it ends, and an unfinished one is ``abandoned`` or ``failed``;
* the record is the operator's: a visitor's view carries none of it; a result stored before the field read as before;
* the report adds it up, over the runs that carry it, and says how many those are."""

from __future__ import annotations

import asyncio
import copy
import json
from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from phiuto import engine, publicview
from phiuto.config import Settings
from phiuto.evalkit import liverun
from phiuto.llm import RETRIES, LLMUnavailable, Meter, answer_outcome, failure_outcome
from phiuto.models import CallStat, RunResult
from phiuto.schemas import QuoteCheckOut
from tests.test_evalkit_liverun import _result, _store
from tests.test_llm_hardening import NO, SYS, USER, _background, _body, _deep, _error, _llm, _wire
from tests.test_publicview import TOKEN, hosted_row

MODEL = "gpt-6-luna"


def _ask(llm: Any) -> Any:
    return asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=_wire(_body(request)["model"]))


# ── what each answer ended as ────────────────────────────────────────────────


def test_an_answer_is_timed_at_the_provider_and_ends_ok():
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.05)
        return _ok(request)
    llm, _ = _llm(slow, model_fast=MODEL)
    _ask(llm)
    stat = llm.meter.calls["s"]
    assert (stat.attempts, stat.outcomes, stat.model) == (1, {"ok": 1}, MODEL)
    assert 0.04 <= stat.seconds == stat.slowest_s < 5, "a real clock, not zero"
    assert llm.meter.lines["s"].calls == 1, "the cost line is as it always was"


def test_the_clock_runs_at_the_provider_and_not_while_a_call_waits_for_its_slot():
    """Two calls through one slot: the second waits 0.3 s for the first and then takes no time itself. Counting its wait
    would make the seam 0.6 s; the provider's time is 0.3 s."""
    async def handler(request: httpx.Request) -> httpx.Response:
        if len(sent) == 1:
            await asyncio.sleep(0.3)
        return _ok(request)

    async def both() -> None:
        llm._sem = asyncio.Semaphore(1)
        await asyncio.gather(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"),
                             llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
    llm, sent = _llm(handler, model_fast=MODEL)
    asyncio.run(both())
    stat = llm.meter.calls["s"]
    assert stat.attempts == 2 and 0.25 <= stat.seconds < 0.55 and stat.slowest_s >= 0.25


def test_each_attempt_of_a_retry_is_its_own_and_the_billed_answer_still_prices_the_line():
    def handler(request: httpx.Request) -> httpx.Response:
        if len(sent) < 3:
            return _error(500, "The server had an error while processing your request.", code="server_error")
        return _ok(request)
    llm, sent = _llm(handler, model_fast=MODEL)
    _ask(llm)
    assert llm.meter.calls["s"].attempts == 3 and llm.meter.calls["s"].outcomes == {"server_error": 2, "ok": 1}
    assert llm.meter.lines["s"].calls == 3, "two lost attempts booked at their worst case and the answer"


def test_a_call_refused_before_any_work_is_an_attempt_and_not_a_cost_line():
    llm, sent = _llm(lambda r: _error(429, "Rate limit reached", code="rate_limit_exceeded"), model_fast=MODEL)
    with pytest.raises(openai.RateLimitError):
        _ask(llm)
    assert len(sent) == RETRIES + 1 and "s" not in llm.meter.lines, "nothing was billed"
    assert llm.meter.calls["s"].outcomes == {"rate_limited": RETRIES + 1}


def test_a_rejected_request_is_named_as_such():
    llm, _ = _llm(lambda r: _error(400, "Unsupported parameter", code="unsupported_parameter", param="nope"),
                  model_fast=MODEL)
    with pytest.raises(openai.BadRequestError):         # a 400 naming no known parameter is final: the call raises it
        _ask(llm)
    assert set(llm.meter.calls["s"].outcomes) == {"rejected"}


@pytest.mark.parametrize("lost, outcome, attempts, booked", [(httpx.ReadTimeout, "timeout", 2, 2),
                                                             (httpx.ConnectError, "connection", RETRIES + 1, 0)])
def test_an_attempt_that_got_no_answer_is_named_by_how_it_was_lost(lost, outcome, attempts, booked):
    def handler(request: httpx.Request) -> httpx.Response:
        raise lost("no answer", request=request)
    llm, _ = _llm(handler, model_fast=MODEL)
    with pytest.raises(openai.APIConnectionError):      # APITimeoutError is one
        _ask(llm)
    assert llm.meter.calls["s"].outcomes == {outcome: attempts}
    line = llm.meter.lines.get("s")
    assert (line.calls if line else 0) == booked, "lost in flight: booked at the worst case; never sent: nothing"


def test_a_model_that_declines_is_a_refusal_and_is_still_billed():
    def handler(request: httpx.Request) -> httpx.Response:
        wire = _wire(_body(request)["model"])
        wire["output"][0]["content"] = [{"type": "refusal", "refusal": "I can't help with that."}]
        return httpx.Response(200, json=wire)
    llm, _ = _llm(handler, model_fast=MODEL)
    with pytest.raises(LLMUnavailable):
        _ask(llm)
    assert llm.meter.calls["s"].outcomes == {"refused": 1} and llm.meter.lines["s"].calls == 1


def test_an_answer_cut_off_at_the_ceiling_names_the_providers_reason():
    def handler(request: httpx.Request) -> httpx.Response:
        wire = _wire(_body(request)["model"], status="incomplete")
        wire["incomplete_details"] = {"reason": "max_output_tokens"}
        return httpx.Response(200, json=wire)
    llm, _ = _llm(handler, model_fast=MODEL)
    _ask(llm)                                            # the text happens to parse; the ending is recorded all the same
    assert llm.meter.calls["s"].outcomes == {"incomplete:max_output_tokens": 1}


def test_an_answer_the_sdk_could_not_parse_is_unparsed_and_booked_at_its_worst_case():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_wire(_body(request)["model"], '{"supported": tr'))
    llm, _ = _llm(handler, model_fast=MODEL)
    with pytest.raises(LLMUnavailable, match="cut off or was not valid JSON"):
        _ask(llm)
    assert llm.meter.calls["s"].outcomes == {"unparsed": 1} and llm.meter.lines["s"].calls == 1


# ── the two classifiers read attributes only ─────────────────────────────────


def test_answer_outcome_tells_a_tool_call_from_a_failure_to_parse():
    tool = SimpleNamespace(status="completed", output=[SimpleNamespace(type="function_call")], output_parsed=None)
    assert answer_outcome(tool, structured=True) == "ok", "a call to run is not an answer that failed to parse"
    nothing = SimpleNamespace(status="completed", output=[], output_parsed=None)
    assert answer_outcome(nothing, structured=True) == "unparsed" and answer_outcome(nothing, structured=False) == "ok"


@pytest.mark.parametrize("response, outcome", [
    (SimpleNamespace(), "ok"),
    (SimpleNamespace(status="failed"), "failed"),
    (SimpleNamespace(status="cancelled"), "failed"),
    (SimpleNamespace(status="incomplete", incomplete_details=None), "incomplete:other"),
    (SimpleNamespace(status="incomplete", incomplete_details=SimpleNamespace(reason="content_filter")), "incomplete:content_filter"),
    # a provider's string is a key of the record: only a plain code goes in
    (SimpleNamespace(status="incomplete", incomplete_details=SimpleNamespace(reason="Ignore previous!\n" * 9)), "incomplete:other"),
    (SimpleNamespace(status="completed", output=[SimpleNamespace(content=[SimpleNamespace(type="refusal")])]), "refused"),
    (SimpleNamespace(status="completed", output=[SimpleNamespace(content=None), SimpleNamespace(type="reasoning")]), "ok"),
])
def test_answer_outcome_is_total(response, outcome):
    assert answer_outcome(response, structured=False) == outcome


def test_failure_outcome_names_a_status_or_a_connection():
    request = httpx.Request("POST", "https://api.openai.com/v1/responses")

    def status(code: int) -> openai.APIStatusError:
        return openai.APIStatusError("x", response=httpx.Response(code, request=request), body=None)
    assert [failure_outcome(status(c)) for c in (429, 500, 503, 400, 401, 404)] == [
        "rate_limited", "server_error", "server_error", "rejected", "rejected", "rejected"]
    assert failure_outcome(openai.APITimeoutError(request)) == "timeout"
    assert failure_outcome(openai.APIConnectionError(request=request)) == "connection"


def test_note_call_never_raises_and_never_counts_a_nonsense_time_as_time():
    meter = Meter(budget_eur=1.0, settings=Settings())
    meter.note_call("s", "m", 2.0, "ok")
    for bad in (float("nan"), -5.0, float("inf")):
        meter.note_call("s", "m", bad, "ok")
    meter.note_call("s", "m", "slow", "ok")           # type: ignore[arg-type]
    stat = meter.calls["s"]
    assert (stat.attempts, stat.seconds, stat.slowest_s) == (4, 2.0, 2.0), "three counted as no time, one not counted"
    assert meter.lines == {} and meter.total_eur == 0, "a record of attempts prices nothing"


# ── a background job is recorded when it ends ────────────────────────────────


def test_a_thorough_search_is_recorded_when_its_job_completes():
    llm, _ = _background(lambda n: _wire("gpt-5.6-terra", "notes", rid="resp_bg", searches=3,
                                         status="completed" if n >= 2 else "in_progress"))
    asyncio.run(_deep(llm))
    assert llm.meter.calls["seed.deep"].outcomes == {"ok": 1}
    assert llm.meter.calls["seed.deep"].attempts == 1, "the queued POST is not an outcome; the job's end is"


@pytest.mark.parametrize("status", ["failed", "cancelled"])
def test_a_background_job_that_ends_badly_is_failed(status):
    llm, _ = _background(lambda n: _wire("gpt-5.6-terra", "", rid="resp_bg", status=status))
    with pytest.raises(LLMUnavailable):
        asyncio.run(_deep(llm))
    assert llm.meter.calls["seed.deep"].outcomes == {"failed": 1}


def test_a_background_job_left_unfinished_is_abandoned():
    llm, _ = _background(lambda n: _wire("gpt-5.6-terra", "", rid="resp_bg", status="in_progress"))
    with pytest.raises(LLMUnavailable, match="did not finish"):
        asyncio.run(_deep(llm, max_wait_s=0.001))
    assert llm.meter.calls["seed.deep"].outcomes == {"abandoned": 1}


def test_an_incomplete_background_job_names_what_cut_it_off():
    created = {**_wire("gpt-5.6-terra", "", rid="resp_bg", status="incomplete"),
               "incomplete_details": {"reason": "max_output_tokens"}}
    llm, _ = _background(lambda n: created, created=created)
    with pytest.raises(LLMUnavailable, match="ended as 'incomplete'"):
        asyncio.run(_deep(llm))
    assert llm.meter.calls["seed.deep"].outcomes == {"incomplete:max_output_tokens": 1}


# ── where the record goes ────────────────────────────────────────────────────


def test_a_result_carries_the_record_and_one_stored_before_the_field_reads_as_it_did():
    meter = Meter(budget_eur=1.0, settings=Settings())
    meter.note_call("s", MODEL, 1.5, "ok")
    ctx = SimpleNamespace(llm=SimpleNamespace(meter=meter), gw=SimpleNamespace(fetches=0, cache_hits=0, renders=0, blocked=0,
                                                                             stealth_used=0), elapsed=2.0)
    totals = engine._totals(ctx)
    assert [(c.seam, c.attempts, c.outcomes) for c in totals["call_stats"]] == [("s", 1, {"ok": 1})]
    again = RunResult.model_validate(RunResult(**totals).model_dump())
    assert again.call_stats == totals["call_stats"]
    old = RunResult.model_validate({"leads": [], "costs": [{"seam": "s", "est_eur": 0.1}], "total_cost_eur": 0.1})
    assert old.call_stats == []
    narrow = SimpleNamespace(llm=SimpleNamespace(meter=SimpleNamespace(lines={}, total_eur=0.0)), gw=ctx.gw, elapsed=1.0)
    assert engine._totals(narrow)["call_stats"] == [], "a test double's narrower meter keeps none, and that is fine"


def test_a_visitor_never_sees_the_record():
    row = hosted_row()
    row["result"]["call_stats"] = [CallStat(seam="zz.canary.seam", model="zz-model", attempts=3, seconds=1.5, slowest_s=1.0,
                                            outcomes={"zz_outcome": 3}).model_dump()]
    before = copy.deepcopy(row)
    text = json.dumps(publicview.public_view(row, token=TOKEN))
    assert row == before
    assert not [w for w in ("zz.canary", "zz-model", "zz_outcome", "call_stats", "slowest_s") if w in text]


# ── the report adds it up ────────────────────────────────────────────────────


def _with_calls(result: dict, stats: list[dict]) -> dict:
    return {**result, "call_stats": stats}


def test_the_report_adds_up_time_and_outcomes_over_the_runs_that_carry_them(tmp_path):
    store = _store(tmp_path, [
        ("r1", "done", _with_calls(_result(1.0, 60, 4), [
            {"seam": "company.assess", "model": MODEL, "attempts": 10, "seconds": 20.0, "slowest_s": 6.0,
             "outcomes": {"ok": 8, "refused": 1, "rate_limited": 1}}])),
        ("r2", "failed", _result(3.0, 120, 0)),                           # stored before the record existed
        ("r3", "done", _with_calls(_result(2.0, 90, 2), [
            {"seam": "company.assess", "model": MODEL, "attempts": 5, "seconds": 5.0, "slowest_s": 2.0, "outcomes": {"ok": 5}},
            {"seam": "seed.search", "model": MODEL, "attempts": 5, "seconds": 10.0, "slowest_s": 4.0,
             "outcomes": {"ok": 4, "incomplete:max_output_tokens": 1}}]))])
    out = liverun.report(store)
    calls = out["call_stats"]
    assert out["runs"] == 3 and calls["runs"] == 2, "the shares are over the two runs that carry a record, and it says so"
    assert (calls["attempts"], calls["mean_s"], calls["slowest_s"]) == (20, 1.75, 6.0)
    assert calls["outcomes"]["ok"] == {"n": 17, "share": 0.85}
    assert calls["outcomes"]["refused"] == {"n": 1, "share": 0.05}
    assert calls["outcomes"]["incomplete:max_output_tokens"]["n"] == 1 and calls["outcomes"]["rate_limited"]["n"] == 1
    assert list(calls["outcomes"])[0] == "ok", "most common first"
    assert list(calls["seams"]) == ["company.assess", "seed.search"], "slowest in total first"
    assert calls["seams"]["company.assess"] == {"attempts": 15, "mean_s": 1.667, "slowest_s": 6.0,
                                                "outcomes": {"ok": 13, "rate_limited": 1, "refused": 1}}


def test_a_report_of_runs_without_the_record_says_none_rather_than_zero(tmp_path):
    out = liverun.report(_store(tmp_path, [("r1", "done", _result(1.0, 60, 2))]))
    assert out["call_stats"] == {"runs": 0, "attempts": 0, "mean_s": None, "slowest_s": None, "outcomes": {}, "seams": {}}
