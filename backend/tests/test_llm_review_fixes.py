"""Fixes from the third review round, on the model spine's money and failure controls (each reproduced first, by a script that
asked the real code, then fixed; each test below fails without its fix).

* an answer that names no usage, or says it failed, is booked at its worst case — never at nothing;
* a stored background response is deleted even when a second cancel arrives during the clean-up;
* a 403 that says the KEY lacks a scope is the account's fault, not a model to skip; the retry loop is bounded by how much
  there is to change, not by a number a longer ladder outgrows;
* the breaker's two causes stay apart (a free moderation answer cannot reopen an account that is out of credit);
* an attempt that raised an error of a kind nobody named is still an attempt in the call record, and a cancel is none;
* the probe goes back through the REAL wiring (``start_public`` / ``_finished``), not only through the method;
* the offline fixture web is never queued behind itself, and a busy domain is neither a refusal by rule nor remembered."""

from __future__ import annotations

import asyncio
import dataclasses
import json

import httpx
import openai
import pytest

from phiuto import gateway as gateway_module
from phiuto import llm as llm_module
from phiuto import tenancy
from phiuto.config import Settings
from phiuto.gateway import Gateway, fixture_transport
from phiuto.llm import (MAX_OUTPUT_TOKENS, LLMFatal, LLMUnavailable, Meter, OpenAILLM, SearchOptions, cost_unreported)
from phiuto.schemas import CandidatesOut, QuoteCheckOut
from tests.conftest import SITE
from tests.test_llm_hardening import NO, SYS, USER, _background, _body, _deep, _error, _llm, _wire, _worst_structured
from tests.test_public_mode import NEIGHBOUR, VISITOR, _two_faults, held, public_config, public_runs
from tests.test_strategy import FIXTURE_WEB

MODEL = "gpt-6-luna"
HEALTH = llm_module.PROVIDER_HEALTH


def _ask(llm: OpenAILLM) -> object:
    return asyncio.run(llm.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))


# ── an answer whose cost nobody states is booked at the most it can have been ────────────────────────────────────


def test_an_answer_that_names_no_usage_is_booked_at_its_worst_case_not_at_nothing():
    def handler(request: httpx.Request) -> httpx.Response:
        wire = _wire(_body(request)["model"])
        wire["usage"] = None                                # the SDK types the field optional
        return httpx.Response(200, json=wire)
    llm, _ = _llm(handler, model_fast=MODEL)
    _ask(llm)
    assert llm.meter.lines["s"].est_eur == pytest.approx(_worst_structured(MODEL), abs=1e-5), "not €0"
    assert llm.meter.held == {} and llm.meter.calls["s"].outcomes == {"ok": 1}


def test_an_answer_that_says_it_failed_is_booked_at_its_worst_case_even_when_it_reports_usage():
    llm, _ = _llm(lambda r: httpx.Response(200, json=_wire(_body(r)["model"], status="failed", tokens=(10, 1))),
                  model_fast=MODEL)
    try:
        _ask(llm)                                            # whether the seam then reads an answer is its own business
    except LLMUnavailable:
        pass
    assert llm.meter.lines["s"].est_eur == pytest.approx(_worst_structured(MODEL), abs=1e-5)
    assert llm.meter.held == {} and llm.meter.calls["s"].outcomes == {"failed": 1}


def test_cost_unreported_reads_attributes_only():
    assert cost_unreported(type("R", (), {"usage": None, "status": "completed"})()) is True
    assert cost_unreported(type("R", (), {"usage": object(), "status": "cancelled"})()) is True
    used = type("U", (), {"input_tokens": 1000, "output_tokens": 0})()
    assert cost_unreported(type("R", (), {"usage": used, "status": "completed"})()) is False
    assert cost_unreported(type("R", (), {"usage": used, "status": "incomplete"})()) is False, "reports what it cost"
    assert cost_unreported(type("R", (), {"usage": object(), "status": "completed"})()) is True, "it names no tokens"
    assert cost_unreported(object()) is True, "no usage attribute at all"


def test_a_background_job_that_completes_without_usage_is_booked_at_its_worst_case():
    llm, seen = _background(lambda n: {**_wire("gpt-5.6-terra", "notes", rid="resp_bg", searches=3,
                                               status="completed" if n >= 2 else "in_progress"), "usage": None})
    asyncio.run(_deep(llm))
    line = llm.meter.lines["seed.deep"]
    assert line.output_tokens == MAX_OUTPUT_TOKENS["background"] and line.searches == 40, "the worst case, not €0"
    assert llm.meter.held == {} and ("DELETE", "/v1/responses/resp_bg") in seen
    assert llm.meter.calls["seed.deep"].outcomes == {"ok": 1}


# ── llm-02: however a stored job ends, it is deleted — a second cancel included ───────────────────────────────────


def test_a_second_cancel_during_the_cleanup_does_not_leave_the_stored_response_behind():
    seen: list[tuple[str, str]] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.method == "DELETE" or request.url.path.endswith("/cancel"):
            await asyncio.sleep(0.2)                         # the clean-up is slow: a second cancel lands inside it
            return httpx.Response(200, json={"id": "resp_bg", "object": "response", "deleted": True}
                                  if request.method == "DELETE" else _wire("gpt-5.6-terra", "", status="cancelled", rid="resp_bg"))
        if request.method == "GET":
            return httpx.Response(200, json=_wire("gpt-5.6-terra", "", rid="resp_bg", status="in_progress"))
        return httpx.Response(200, json={**_wire(_body(request)["model"], "", rid="resp_bg", status="queued"),
                                         "output": [], "usage": None})
    llm = OpenAILLM(Settings(openai_api_key="sk-" + "x" * 40, model_strong="gpt-5.6-terra", model_fast="gpt-5.6-luna"),
                    budget_eur=5.0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    llm.poll_interval_s, llm.retry_backoff_s = 0.01, 0.0

    async def body() -> None:
        task = asyncio.create_task(_deep(llm, 30))
        while sum(1 for m, _p in seen if m == "GET") < 2:
            await asyncio.sleep(0.005)                       # polling now
        task.cancel()
        await asyncio.sleep(0.05)                            # the cancel request of the clean-up is in flight
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(body())
    assert ("POST", "/v1/responses/resp_bg/cancel") in seen and ("DELETE", "/v1/responses/resp_bg") in seen
    assert llm.meter.held == {} and llm.meter.lines["seed.deep"].calls == 1, "still booked at its worst case"


# ── a scope is the KEY's fault; the loop is bounded by what there is to change ────────────────────────────────────


def test_a_403_that_names_a_missing_scope_is_the_keys_fault_and_skips_no_model():
    llm, sent = _llm(lambda r: _error(403, "You have insufficient permissions for this operation. Missing scopes: "
                                           "model.request. Check that you have the correct role in your organization.",
                                      code=None))
    with pytest.raises(LLMFatal, match="rejected the API key"):
        _ask(llm)
    assert len(sent) == 1, "no walk down the model ladder: every model is refused the same way"
    assert HEALTH.faults == 1, "an account fault, so the breaker counts it"


def test_a_403_that_names_a_model_still_skips_to_the_next_model():
    def handler(request: httpx.Request) -> httpx.Response:
        if len(sent) == 1:
            return _error(403, f"Project `proj_x` does not have access to model `{_body(request)['model']}`",
                          code="model_not_found")
        return httpx.Response(200, json=_wire(_body(request)["model"]))
    llm, sent = _llm(handler)
    _ask(llm)
    assert len(sent) == 2 and sent[0]["model"] != sent[1]["model"] and HEALTH.faults == 0


def test_the_retry_loop_outlasts_a_long_ladder_with_every_optional_extra_rejected():
    """An account with only the last strong model, whose project rejects three optional extras, needs one request per
    missing rung, one per extra and the one that works — the loop's bound has to grow with the ladder."""
    last = llm_module.STRONG_MODELS[-1]
    rejected = ["prompt_cache_key", "user_location", "include"]

    def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        if body["model"] != last:
            return _error(404, f"The model `{body['model']}` does not exist", code="model_not_found")
        for param in rejected:
            if param in body or any(param in json.dumps(t) for t in body.get("tools", [])):
                return _error(400, f"Unknown parameter: '{param}'.", code="unknown_parameter", param=param)
        return httpx.Response(200, json=_wire(last, NO))
    llm, sent = _llm(handler)
    asyncio.run(llm.search("s", "sys", "user", QuoteCheckOut, options=SearchOptions(country="SE")))
    assert len(sent) == (len(llm_module.STRONG_MODELS) - 1) + len(rejected) + 1 and sent[-1]["model"] == last


# ── the breaker keeps its two causes apart ────────────────────────────────────────────────────────────────────────


def test_a_free_moderation_answer_cannot_reopen_an_account_that_is_out_of_credit():
    _two_faults(HEALTH)
    assert HEALTH.down()
    HEALTH.ok(moderation=True)              # a scout already running keeps getting moderation answers: they are free
    assert HEALTH.down() and HEALTH.faults == 2, "the Responses endpoint's faults stand until a Responses answer"
    HEALTH.ok()
    assert not HEALTH.down()


def test_a_responses_answer_still_cannot_close_a_moderation_trip():
    HEALTH.fault(trips=True)
    HEALTH.ok()
    assert HEALTH.down(), "the Responses endpoint answered; the moderation endpoint has not"
    HEALTH.ok(moderation=True)
    assert not HEALTH.down()


# ── the call record: an error of a kind nobody named is an attempt; a cancel is none ───────────────────────────────


def test_an_error_of_an_unnamed_kind_is_recorded_and_a_cancel_is_not():
    llm, _ = _llm(_ok_handler, model_fast=MODEL)

    async def boom(*args, **kwargs):
        raise RuntimeError("the SDK broke in a way nobody named")
    llm._client.responses.parse = boom                      # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        _ask(llm)
    assert llm.meter.calls["s"].outcomes == {"error": 1}
    assert llm.meter.lines["s"].calls == 1, "it may have been billed: booked at the worst case as before"

    slow, _ = _llm(_ok_handler, model_fast=MODEL)

    async def hang(*args, **kwargs):
        await asyncio.sleep(30)
    slow._client.responses.parse = hang                     # type: ignore[method-assign]

    async def cancelled() -> None:
        task = asyncio.create_task(slow.structured("s", SYS, USER, QuoteCheckOut, tier="fast"))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(cancelled())
    assert slow.meter.calls == {} and slow.meter.lines["s"].calls == 1, "booked, but no outcome of the provider's"


def _ok_handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=_wire(_body(request)["model"]))


# ── the probe goes back through the real wiring ───────────────────────────────────────────────────────────────────


def test_a_probe_scout_that_is_cancelled_gives_the_probe_back_through_the_real_wiring(settings):
    """``_finished`` releases the probe (tenancy.py): with that line removed, every test of the breaker still passed,
    because they call ``release_probe`` themselves."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        _two_faults(HEALTH)
        HEALTH.last_fault -= HEALTH.COOL_DOWN_S + 1         # the cool-down has passed: the next scout is the probe
        first = runs.start_public(SITE, client_ip=VISITOR)
        live = runs._live[first.run_id]
        assert HEALTH.probe_at is not None and live.probe_token == HEALTH.probe_at
        with pytest.raises(tenancy.RunRefused):
            runs.start_public(SITE, client_ip=NEIGHBOUR)    # the probe is out: nobody else gets in
        live.engine.cancel(first.run_id)                    # it ends without asking the provider anything
        await runs.wait(first.run_id)
        await asyncio.sleep(0)
        assert HEALTH.probe_at is None, "given back by _finished"
        runs.start_public(SITE, client_ip=NEIGHBOUR)        # the next visitor is the new probe
        await runs.shutdown()
        control.close()
    asyncio.run(body())


def test_a_probe_scout_that_never_starts_gives_the_probe_back(settings, monkeypatch):
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        _two_faults(HEALTH)
        HEALTH.last_fault -= HEALTH.COOL_DOWN_S + 1

        def refuse(*args, **kwargs):
            raise RuntimeError("the run could not be launched")
        monkeypatch.setattr(runs, "_launch", refuse)
        with pytest.raises(RuntimeError):
            runs.start_public(SITE, client_ip=VISITOR)
        assert HEALTH.probe_at is None, "given back by start_public's failure path"
        control.close()
        await runs.shutdown()
    asyncio.run(body())


# ── the gateway: the offline web is never queued behind itself; a busy domain is not a refusal by rule ───────────────


def test_the_offline_fixture_web_is_never_queued_behind_itself(settings, store):
    """Nine offline scouts in a row ended refusing their own seller's homepage: the process-wide slot advanced a second a
    fetch, and nothing there ever sleeps to let it drain."""
    gateway_module._DOMAIN_NEXT_SLOT.clear()
    slow = dataclasses.replace(settings, per_domain_interval_s=1.0)

    async def body() -> None:
        gw = Gateway(slow, store, transport=fixture_transport(FIXTURE_WEB), trust_transport=True)
        try:
            for _ in range(80):                              # the live path refuses past ~31
                await gw._politeness(f"https://{SITE}/x")
        finally:
            await gw.aclose()
    asyncio.run(body())
    assert SITE not in gateway_module._DOMAIN_NEXT_SLOT


def test_a_busy_domain_is_not_a_refusal_by_rule_and_is_not_remembered_for_the_run(settings, store, monkeypatch):
    async def body() -> tuple:
        gw = Gateway(settings, store, transport=fixture_transport(FIXTURE_WEB), trust_transport=True)
        told: list[dict] = []
        gw.on_fetch = told.append
        real, asked = gw._politeness, []

        async def busy_once(url: str) -> None:
            asked.append(url)
            if len(asked) == 1:
                raise gateway_module.GatewayRefused(gateway_module._QUEUE_FULL)
            await real(url)
        monkeypatch.setattr(gw, "_politeness", busy_once)
        try:
            first = await gw.fetch(f"https://{SITE}/")
            second = await gw.fetch(f"https://{SITE}/")      # asked again: not served from a remembered refusal
            return first, second, gw.refused, told
        finally:
            await gw.aclose()
    first, second, refused, told = asyncio.run(body())
    assert first.outcome == "gateway_refused" and second.outcome == "ok"
    assert refused == 0, "busy is not a refusal by rule"
    assert [row["outcome"] for row in told][:1] == ["error"], "reported as not read this time, not as 'not fetched by rule'"


def test_a_refusal_by_rule_is_still_counted_and_remembered(settings, store):
    async def body() -> tuple:
        gw = Gateway(settings, store, transport=fixture_transport(FIXTURE_WEB), trust_transport=True)
        try:
            first = await gw.fetch("https://www.linkedin.com/in/someone")
            second = await gw.fetch("https://www.linkedin.com/in/someone")
            return first, second, gw.refused, gw.cache_hits
        finally:
            await gw.aclose()
    first, second, refused, hits = asyncio.run(body())
    assert first.outcome == second.outcome == "gateway_refused" and refused == 1 and hits == 1


# ── the operator is told when the breaker opens and closes (nothing else did) ─────────────────────────────────────────


def test_the_breaker_says_once_when_it_opens_and_once_when_it_closes(caplog):
    import logging
    caplog.set_level(logging.WARNING, logger="phiuto.llm")
    said = lambda word: [r for r in caplog.records if word in r.getMessage()]      # noqa: E731
    HEALTH.fault()
    assert not said("breaker"), "one fault is not an open breaker"
    HEALTH.last_fault -= HEALTH.DEBOUNCE_S + 1
    HEALTH.fault()
    assert len(said("breaker OPEN")) == 1 and "300 s" in said("breaker OPEN")[0].getMessage()
    HEALTH.last_fault -= HEALTH.DEBOUNCE_S + 1
    HEALTH.fault()                                          # a third fault while open: nothing new to say
    assert len(said("breaker OPEN")) == 1
    HEALTH.ok()
    HEALTH.ok()                                             # and a second answer is not a second closing
    assert len(said("breaker closed")) == 1
