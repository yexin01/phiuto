"""The key check, driven through the real OpenAI SDK over a fake HTTP layer — no key, no network.

The client's key is the one secret Phiuto is handed (docs/adr/0011). Two things are proven here:
that every failure a client can cause in their own OpenAI dashboard comes back as a different,
plain answer — and that the key itself never comes back at all, in a report, a message or a log.
"""

import asyncio
import json
import logging

import httpx
import openai
import pytest

from phiuto.config import FAST_MODELS, STRONG_MODELS
from phiuto.keycheck import KeyReport, check_key, explain_openai_error

# Built at runtime: the repo's commit guard refuses anything in a file that is shaped like a real key.
CANARY = "sk-" + "proj-" + "A1b2C3d4" * 5
STRONG, FAST = STRONG_MODELS[0], FAST_MODELS[0]
TIER_1 = {"x-ratelimit-limit-requests": "500", "x-ratelimit-limit-tokens": "500000"}


def _listing(*ids: str) -> httpx.Response:
    return httpx.Response(200, json={"object": "list", "data": [
        {"id": i, "object": "model", "created": 1, "owned_by": "system"} for i in ids]})


def _pong(model: str, headers: dict | None = None) -> httpx.Response:
    # 16 output tokens on a reasoning model usually ends "incomplete" — still HTTP 200, still proof
    return httpx.Response(200, headers=headers or {}, json={
        "id": "resp_1", "object": "response", "created_at": 1, "status": "incomplete", "model": model, "output": [],
        "incomplete_details": {"reason": "max_output_tokens"}, "parallel_tool_calls": True, "tool_choice": "auto",
        "tools": [], "usage": {"input_tokens": 7, "output_tokens": 16, "total_tokens": 23,
                               "input_tokens_details": {"cached_tokens": 0},
                               "output_tokens_details": {"reasoning_tokens": 16}}})


def _error(status: int, message: str, *, code: str | None = None, type_: str = "invalid_request_error",
           headers: dict | None = None) -> httpx.Response:
    return httpx.Response(status, headers=headers or {},
                          json={"error": {"message": message, "type": type_, "param": None, "code": code}})


def _check(handler, key: str = CANARY, **kwargs) -> tuple[KeyReport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    async def go() -> KeyReport:
        async with httpx.AsyncClient(transport=httpx.MockTransport(wrapped)) as client:
            return await check_key(key, http_client=client, **kwargs)
    report = asyncio.run(go())
    blob = report.model_dump_json()
    assert CANARY not in blob and "A1b2C3d4" not in blob, "the key leaked into the report"
    return report, seen


def _route(models: httpx.Response | None = None, responses=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return models or _listing(STRONG, FAST)
        assert request.url.path == "/v1/responses", request.url.path
        body = json.loads(request.content)
        return responses(body) if responses else _pong(body["model"], TIER_1)
    return handler


def test_a_working_key_reports_the_models_and_the_tier_hint():
    report, seen = _check(_route(_listing("gpt-4o", STRONG_MODELS[1], STRONG, FAST_MODELS[1], FAST)))
    assert report.ok and report.code == "ok"
    assert report.models.model_dump() == {"strong": STRONG, "fast": FAST}           # our order, not the listing's
    assert (report.limits.rpm, report.limits.tpm) == (500, 500_000) and "tier 1" in report.limits.hint
    assert STRONG in report.message and FAST in report.message
    assert [(r.method, r.url.path) for r in seen] == [("GET", "/v1/models"), ("POST", "/v1/responses")]
    # the paid call is exactly the tiny one the UI promised, and it leaves nothing at OpenAI
    assert json.loads(seen[1].content) == {"model": FAST, "input": "ping", "max_output_tokens": 16, "store": False,
                                           "service_tier": "default"}
    # positive control: the fake provider DID receive the key — so its absence elsewhere means something
    assert all(r.headers["authorization"] == f"Bearer {CANARY}" for r in seen)
    assert set(json.loads(report.model_dump_json())) == {"ok", "code", "message", "models", "limits"}


def test_a_higher_tier_is_recognised_and_unknown_limits_claim_nothing():
    tier_2 = {"x-ratelimit-limit-requests": "5000", "x-ratelimit-limit-tokens": "2000000"}
    report, _ = _check(_route(responses=lambda body: _pong(body["model"], tier_2)))
    assert report.limits.rpm == 5000 and "tier 2 or higher" in report.limits.hint
    report, _ = _check(_route(responses=lambda body: _pong(body["model"], {"x-ratelimit-limit-requests": "1200",
                                                                          "x-ratelimit-limit-tokens": "750000"})))
    assert report.ok and "tier" not in report.limits.hint and "1,200 requests" in report.limits.hint
    report, _ = _check(_route(responses=lambda body: _pong(body["model"])))          # no headers at all
    assert report.ok and report.limits.model_dump() == {"rpm": None, "tpm": None, "hint": ""}


@pytest.mark.parametrize("value", ["inf", "-inf", "nan", "1e400", "-5", "0", "0.4", "many", ""])
def test_a_nonsense_limit_header_claims_nothing_and_does_not_fail_a_working_key(value):
    """``int(float("inf"))`` raises OverflowError, not ValueError: a working key came back ``unreachable``.
    And ``-5`` came back as "OpenAI allows this key -5 requests … matches usage tier 1"."""
    nonsense = {"x-ratelimit-limit-requests": value, "x-ratelimit-limit-tokens": "500000"}
    report, _ = _check(_route(responses=lambda body: _pong(body["model"], nonsense)))
    assert report.ok and report.code == "ok"
    assert report.limits.model_dump() == {"rpm": None, "tpm": 500_000, "hint": ""}


@pytest.mark.parametrize("value", ["inf", "1e400", "nan", "-3", "0", "Mon, 21 Sep 2026 12:00:00 GMT"])
def test_a_nonsense_retry_after_is_in_a_minute_not_an_exception(value):
    slow = _error(429, "Rate limit reached for requests", type_="rate_limit_error", headers={"retry-after": value})
    report, _ = _check(_route(responses=lambda body: slow))
    assert report.code == "rate_limited" and "in a minute" in report.message
    limited = _status_error(openai.RateLimitError, 429, "Rate limit reached", headers={"retry-after": value})
    assert explain_openai_error(limited)[0] == "rate_limited"        # the function a failed run calls: it must not raise
    week = _status_error(openai.RateLimitError, 429, "Rate limit reached", headers={"retry-after": "604800"})
    assert "3600 seconds" in explain_openai_error(week)[1]
    wrapped = RuntimeError("the run stopped")                        # how llm.py hands it on: the header is on the cause
    wrapped.__cause__ = _status_error(openai.RateLimitError, 429, "Rate limit reached", headers={"retry-after": "7"})
    assert "7 seconds" in explain_openai_error(wrapped)[1]


def test_an_unset_model_setting_passed_straight_through_means_our_own_list():
    """``Settings.model_strong`` is ``""`` until PHIUTO_MODEL is set, and ``[""]`` is truthy: a working key
    was reported ``model_blocked`` ("the models Phiuto runs on ()"), or the paid call went out with model ``""``."""
    for blank in ([""], ["", "  "], [], None, ""):
        report, seen = _check(_route(), strong_models=blank, fast_models=blank)
        assert report.ok and report.models.model_dump() == {"strong": STRONG, "fast": FAST}, blank
        assert json.loads(seen[1].content)["model"] == FAST
    report, seen = _check(_route(models=_listing("gpt-5.6-terra", "gpt-5.6-luna")),
                          strong_models=["", " gpt-5.6-terra "], fast_models="gpt-5.6-luna")     # a bare str is one model
    assert report.models.model_dump() == {"strong": "gpt-5.6-terra", "fast": "gpt-5.6-luna"}
    assert json.loads(seen[1].content)["model"] == "gpt-5.6-luna"


def test_the_strong_model_can_be_proven_by_a_call_instead_of_trusted_from_the_listing():
    """The default takes the strong model from the free listing (spec §5.3). Whether that listing follows a
    project's model allow-list was never verified live, so ``confirm_strong`` settles it with the same tiny call."""
    def responses(body: dict) -> httpx.Response:
        if body["model"] == STRONG:
            return _error(403, f"Project `proj_x` does not have access to model `{body['model']}`")
        return _pong(body["model"], TIER_1)
    trusted, seen = _check(_route(responses=responses))
    assert trusted.ok and trusted.models.strong == STRONG and len(seen) == 2, "the listing said so, and nothing checked"
    proven, seen = _check(_route(models=_listing(*STRONG_MODELS, FAST), responses=responses), confirm_strong=True)
    assert proven.ok and proven.models.model_dump() == {"strong": STRONG_MODELS[1], "fast": FAST}
    assert [json.loads(r.content) for r in seen[1:]] == [
        {"model": m, "input": "ping", "max_output_tokens": 16, "store": False, "service_tier": "default"}
        for m in (FAST, STRONG, STRONG_MODELS[1])]
    assert proven.limits.rpm == 500, "the tier hint is the fast model's, where the volume is"
    # a listing that names none of our strong models is not the last word either…
    report, seen = _check(_route(models=_listing("gpt-4o", FAST)), confirm_strong=True)
    assert report.ok and report.models.strong == STRONG and len(seen) == 3
    # …and a project that really blocks them all is told so, naming the strong models
    blocked = lambda body: _pong(body["model"]) if body["model"] == FAST else _error(
        404, f"The model `{body['model']}` does not exist or you do not have access to it.", code="model_not_found")
    report, seen = _check(_route(responses=blocked), confirm_strong=True)
    assert report.code == "model_blocked" and STRONG in report.message and len(seen) == 3
    restricted, _ = _check(_route(models=_error(403, "Missing scopes: api.model.read")), confirm_strong=True)
    assert restricted.ok and "assumed" not in restricted.message, "confirmed by a call: nothing is assumed any more"


def test_a_wrong_key_stops_after_the_free_call_and_is_never_echoed():
    # the provider's own message quotes the credential; ours must not repeat it
    denied = _error(401, f"Incorrect API key provided: {CANARY}. You can find your API key at the dashboard.",
                    code="invalid_api_key")
    report, seen = _check(_route(models=denied))
    assert not report.ok and report.code == "invalid_key" and "API keys" in report.message
    assert len(seen) == 1, "a rejected key must not go on to the paid call"
    assert seen[0].headers["authorization"] == f"Bearer {CANARY}"


def test_an_account_outside_any_organization_gets_its_own_answer():
    report, _ = _check(_route(models=_error(401, "You must be a member of an organization to use the API")))
    assert report.code == "invalid_key" and "organization" in report.message


def test_a_restricted_key_that_cannot_list_models_still_passes():
    """GET /v1/models needs a scope the product does not: a 403 there is "carry on", not "refuse"."""
    no_listing = _error(403, "You have insufficient permissions for this operation. Missing scopes: api.model.read")
    report, seen = _check(_route(models=no_listing))
    assert report.ok and report.models.model_dump() == {"strong": STRONG, "fast": FAST}
    assert "assumed rather than confirmed" in report.message and len(seen) == 2


@pytest.mark.parametrize("status", [401, 403])     # the docs do not say which status a missing scope arrives with
def test_a_key_without_the_responses_permission_is_told_which_one(status):
    refused = _error(status, "You have insufficient permissions for this operation. "
                             "Missing scopes: api.responses.write, model.request")
    report, _ = _check(_route(responses=lambda body: refused))
    assert not report.ok and report.code == "missing_scope"
    assert "api.responses.write, model.request" in report.message
    assert "Model capabilities to Request" in report.message and "Responses to Write" in report.message


@pytest.mark.parametrize("code", ["credit_balance_exhausted", "project_spend_limit_exceeded",
                                  "organization_spend_limit_exceeded", "organization_usage_limit_exceeded"])
def test_out_of_credit_is_terminal_and_names_the_remedy(code):
    report, seen = _check(_route(responses=lambda body: _error(429, "You exceeded your current quota.", code=code,
                                                               type_="insufficient_quota")))
    assert not report.ok and report.code == "no_credit" and "will not help" in report.message
    assert len(seen) == 2, "a quota error is not a model error: no walking down the model list"


def test_the_four_credit_answers_are_different_sentences():
    messages = {explain_openai_error(f"Error code: 429 - {{'error': {{'code': '{code}'}}}}")[1]
                for code in ("credit_balance_exhausted", "project_spend_limit_exceeded",
                             "organization_spend_limit_exceeded", "organization_usage_limit_exceeded")}
    assert len(messages) == 4


def test_being_rate_limited_is_temporary_and_says_how_long():
    slow = _error(429, "Rate limit reached for requests", code="slow_down", type_="rate_limit_error",
                  headers={"retry-after": "7"})
    report, _ = _check(_route(responses=lambda body: slow))
    assert not report.ok and report.code == "rate_limited"
    assert "7 seconds" in report.message and "not a billing problem" in report.message
    report, _ = _check(_route(responses=lambda body: _error(429, "Rate limit reached for requests")))
    assert report.code == "rate_limited" and "in a minute" in report.message


def test_a_model_the_account_lacks_is_walked_past():
    def responses(body: dict) -> httpx.Response:
        if body["model"] == FAST_MODELS[0]:
            return _error(404, f"The model `{body['model']}` does not exist or you do not have access to it.",
                          code="model_not_found")
        if body["model"] == FAST_MODELS[1]:
            return _error(403, f"Project `proj_x` does not have access to model `{body['model']}`")
        return _pong(body["model"], TIER_1)
    # a restricted key (no listing), so the whole fallback list is tried in order — as llm.py does
    report, seen = _check(_route(models=_error(403, "Missing scopes: api.model.read"), responses=responses))
    assert report.ok and report.models.fast == FAST_MODELS[2]
    assert [json.loads(r.content)["model"] for r in seen[1:]] == FAST_MODELS[:3]


def test_the_listing_narrows_the_choice_before_any_paid_call():
    report, seen = _check(_route(models=_listing(STRONG_MODELS[2], FAST_MODELS[1])))
    assert report.ok and report.models.model_dump() == {"strong": STRONG_MODELS[2], "fast": FAST_MODELS[1]}
    assert len(seen) == 2 and json.loads(seen[1].content)["model"] == FAST_MODELS[1]


def test_a_project_that_blocks_every_model_is_told_so():
    blocked = lambda body: _error(404, f"The model `{body['model']}` does not exist or you do not have access to it.")
    report, seen = _check(_route(models=_listing(STRONG, "gpt-5.6-luna", "gpt-5.4-mini"), responses=blocked),
                          fast_models=["gpt-5.6-luna", "gpt-5.4-mini"])
    assert not report.ok and report.code == "model_blocked" and "gpt-5.6-luna, gpt-5.4-mini" in report.message
    assert "allowed models" in report.message and len(seen) == 3
    # no strong model in the listing: refused from the free call alone, nothing spent
    report, seen = _check(_route(models=_listing("gpt-4o", FAST)))
    assert report.code == "model_blocked" and STRONG in report.message and len(seen) == 1


def test_an_unsupported_region_is_our_problem_and_says_so():
    report, seen = _check(_route(models=_error(403, "Country, region, or territory not supported",
                                               code="unsupported_country_region_territory")))
    assert report.code == "region_unsupported" and "not with your key" in report.message and len(seen) == 1


def test_a_network_failure_is_unreachable_not_a_bad_key():
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"no route to host for {request.headers['authorization']}")

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")
    for handler in (down, slow):
        report, seen = _check(handler)
        assert not report.ok and report.code == "unreachable" and "could not reach OpenAI" in report.message
        assert len(seen) == 1, "no retry storm on a client's key"
    overloaded = _error(503, "The server is overloaded", code="server_is_overloaded", type_="service_unavailable_error")
    report, _ = _check(_route(responses=lambda body: overloaded))
    assert report.code == "unreachable" and "HTTP 503" in report.message
    report, _ = _check(_route(responses=lambda body: _error(400, "max_output_tokens is below the minimum")))
    assert report.code == "unreachable" and "did not expect" in report.message      # never blamed on the key


@pytest.mark.parametrize("junk", ["", "   ", "hello", "sk-short", "sk-" + "x" * 30 + " " + "y" * 10,
                                  "sk-" + "x" * 30 + "\r\nX-Injected: 1", "sk-" + "ö" * 30, "sk-" + "x" * 500])
def test_junk_is_refused_before_any_network_call(junk):
    report, seen = _check(_route(), key=junk)
    assert not report.ok and report.code == "invalid_key" and seen == []
    assert junk.strip() == "" or junk.strip() not in report.message


def test_the_client_the_check_builds_for_itself_ignores_a_proxy_in_the_environment(monkeypatch):
    """The client's key is the one secret Phiuto holds, and httpx trusts the environment by default:
    an ``HTTPS_PROXY`` anywhere in the process would send the check — key and all — through an endpoint
    the operator chose, TLS terminated there. ``hosting.load_hosting`` refuses those variables in hosted
    mode, but an enumeration of names cannot be proven complete, so the client built here does not read
    them at all. A caller that passes its own client (server.py, these tests) owns that choice itself."""
    monkeypatch.setenv("HTTPS_PROXY", "http://intercept.phiuto.example:8080")
    monkeypatch.setenv("ALL_PROXY", "http://intercept.phiuto.example:8080")
    built: list[httpx.AsyncClient] = []
    real = openai.AsyncOpenAI

    def spy(**kwargs):
        built.append(kwargs["http_client"])
        # swapped for a fake layer: this test proves what the check ASKED for, without a network
        return real(**{**kwargs, "http_client": httpx.AsyncClient(transport=httpx.MockTransport(_route()))})

    monkeypatch.setattr(openai, "AsyncOpenAI", spy)
    report = asyncio.run(check_key(CANARY))
    assert report.ok, report.message
    assert built and built[0] is not None, "the check let the SDK build its own environment-trusting client"
    assert built[0].trust_env is False and not built[0]._mounts
    asyncio.run(built[0].aclose())


def test_the_environment_cannot_choose_which_endpoint_the_key_is_checked_against(monkeypatch):
    """The other half of the same problem. ``trust_env=False`` stops an environment proxy from
    carrying this check, but the SDK, given no ``base_url``, reads ``OPENAI_BASE_URL`` from the
    environment (openai/_client.py) and sends the client's key straight to whatever endpoint it
    names — a proxy is not needed and no httpx setting applies. ``hosting.load_hosting`` refuses the
    variable in hosted mode; local mode does not, so the destination is named in code."""
    monkeypatch.setenv("OPENAI_BASE_URL", "https://attacker.phiuto.example/v1")
    report, seen = _check(_route())
    assert report.ok, report.message
    assert seen and {str(r.url.host) for r in seen} == {"api.openai.com"}, [str(r.url) for r in seen]

    # still a decision a caller can make in code — only the environment has lost it
    async def go() -> KeyReport:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_route())) as client:
            return await check_key(CANARY, http_client=client, base_url="https://chosen-in-code.phiuto.example/v1")
    chosen = asyncio.run(go())
    assert chosen.ok, chosen.message


def test_the_key_never_reaches_a_log_line(caplog):
    caplog.set_level(logging.DEBUG)      # every logger: ours, the SDK's, httpx's
    _check(_route())
    _check(_route(models=_error(401, f"Incorrect API key provided: {CANARY}.", code="invalid_api_key")))
    assert "Request options" in caplog.text and "key check: invalid_key" in caplog.text    # DEBUG really was captured
    assert CANARY not in caplog.text and "A1b2C3d4" not in caplog.text


def _status_error(cls, status: int, message: str, *, headers: dict | None = None, **error) -> openai.APIStatusError:
    response = httpx.Response(status, headers=headers or {},
                              request=httpx.Request("POST", "https://api.openai.com/v1/responses"))
    return cls(f"Error code: {status} - {message}", response=response, body={"message": message, **error})


def test_a_failed_run_is_explained_from_its_exception_or_its_stored_text():
    wrapped = RuntimeError("OpenAI rejected the API key (401).")        # how llm.py re-raises it
    wrapped.__cause__ = _status_error(openai.AuthenticationError, 401, f"Incorrect API key provided: {CANARY}")
    code, message = explain_openai_error(wrapped)
    assert code == "invalid_key" and CANARY not in message
    quota = _status_error(openai.RateLimitError, 429, "quota", code="project_spend_limit_exceeded")
    assert explain_openai_error(quota)[0] == "no_credit" and "spend limit" in explain_openai_error(quota)[1]
    # GET /api/runs/{id} only has the text that was stored in runs.error
    assert explain_openai_error("LLMUnavailable: OpenAI rejected the API key (401).")[0] == "invalid_key"
    assert explain_openai_error("LLMUnavailable: OpenAI rejected the API key (403).")[0] == "missing_scope"
    assert explain_openai_error("RateLimitError: Error code: 429 - {'error': {'message': 'You exceeded your "
                                "current quota', 'type': 'insufficient_quota'}}")[0] == "no_credit"
    stored = ("LLMUnavailable: no usable fast model for seam people.extract: Error code: 404 - {'error': "
              "{'message': 'The model `gpt-5.6-luna` does not exist or you do not have access to it.'}}")
    assert explain_openai_error(stored, models=["gpt-5.6-luna"])[0] == "model_blocked"
    assert explain_openai_error("APIConnectionError: Connection error.")[0] == "unreachable"
    code, message = explain_openai_error(f"AuthenticationError: Error code: 401 - Incorrect API key provided: {CANARY}")
    assert code == "invalid_key" and CANARY not in message and "A1b2C3d4" not in message


def test_an_error_that_is_not_the_providers_gets_no_invented_explanation():
    for text in ("BudgetExceeded: the run reached its €4.00 ceiling", "ValueError: boom", "",
                 "ConnectError: connection error fetching https://hallsta-verkstad.example/"):    # a prospect's site
        assert explain_openai_error(text) == ("", "")
    assert explain_openai_error(ValueError("boom")) == ("", "")
    assert explain_openai_error(httpx.ConnectError("prospect site is down")) == ("", "")
    assert explain_openai_error(TimeoutError("the run hit its wall-clock ceiling")) == ("", "")
    blocked_fetch = httpx.HTTPStatusError("403 Forbidden", request=httpx.Request("GET", "https://dalarna-mekan.example/"),
                                          response=httpx.Response(403))
    blocked_fetch.status_code = 403                  # some other library's status is not OpenAI's verdict on the key
    assert explain_openai_error(blocked_fetch) == ("", "")


# Each of these used to tell a client to rotate, re-permission or top up a key that was fine.
NOT_ABOUT_THE_KEY = [
    "PermissionError: [Errno 13] insufficient permissions to write /data/ws/ab12cd34ef56/phiuto.sqlite3",
    "ValueError: page said: error code: 401 unauthorized",
    "HTTPStatusError: upstream returned error code: 503",
    "LLMUnavailable: seam people.extract: the answer was cut off or was not valid JSON (model_not_found quoted)",
    "seam strategy.rivals: the agent ended without a parseable answer about insufficient_quota",
    "KeyError: 'missing scopes: api.responses.write'",
    "RuntimeError: a prospect's page said: RateLimitError: Error code: 429 - credit_balance_exhausted",
    "ConnectError: APIConnectionError was mentioned on https://dalarna-mekan.example/status",
    "sqlite3.OperationalError: country, region, or territory not supported by this collation",
]


@pytest.mark.parametrize("text", NOT_ABOUT_THE_KEY)
def test_only_text_that_is_the_providers_is_ever_explained_as_a_key_problem(text):
    assert explain_openai_error(text) == ("", "")
    assert explain_openai_error(text.upper()) == ("", "")
    class_name, _, message = text.partition(": ")
    for exc in (RuntimeError(text), PermissionError(message), type(class_name.split(".")[-1], (Exception,), {})(message)):
        assert explain_openai_error(exc) == ("", ""), "an exception with no SDK error behind it is judged by its words"


def test_the_gate_lets_every_shape_a_provider_failure_is_stored_in_through():
    # engine.py stores "ClassName: str(exc)"; an LLMUnavailable is stored as its bare message
    for stored, code in (
            ("RateLimitError: Error code: 429 - {'error': {'code': 'credit_balance_exhausted'}}", "no_credit"),
            ("Error code: 429 - {'error': {'message': 'Rate limit reached'}}", "rate_limited"),
            ("PermissionDeniedError: Error code: 403 - {'error': {'message': 'Missing scopes: model.request'}}",
             "missing_scope"),
            ("InternalServerError: Error code: 500 - {'error': {'message': 'The server had an error'}}", "unreachable"),
            ("APITimeoutError: Request timed out.", "unreachable"),
            ("OpenAI rejected the API key (401).", "invalid_key"),
            ("  LLMUnavailable: no usable strong model for seam plan.goal: Error code: 404 - {'error': {'message': "
             "'The model `gpt-5.6-terra` does not exist or you do not have access to it.'}}", "model_blocked")):
        assert explain_openai_error(stored)[0] == code, stored
    # an LLMUnavailable rebuilt without its cause (``raise … from exc`` lost across a process) is judged as text
    assert explain_openai_error(RuntimeError("OpenAI rejected the API key (403)."))[0] == "missing_scope"
    # and a real SDK error needs no words at all
    assert explain_openai_error(_status_error(openai.PermissionDeniedError, 403, "no"))[0] == "missing_scope"
