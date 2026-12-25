"""The model layer is current: which models are tried, which money errors are recognised, and the request fields that
decide what a call costs and where a search is localised to. Driven through the real OpenAI SDK over a fake HTTP
layer — no key, no network."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Callable, get_args

import httpx
import pytest
from openai.types.shared.chat_model import ChatModel

import phiuto.config as config
from phiuto.config import FAST_MODELS, STRONG_MODELS, Settings
from phiuto.hosting import Hosting
from phiuto.keycheck import check_key, explain_openai_error
from phiuto.llm import LLMFatal, OpenAILLM, SearchOptions
from phiuto.schemas import CandidatesOut, FollowupOut, ProposedAnglesOut, QuoteCheckOut
from phiuto.tenancy import run_settings

KEY = "sk-" + "test" * 8
ANSWERS = {QuoteCheckOut: {"supported": False, "quote": "", "date": ""}, CandidatesOut: {"candidates": []},
           FollowupOut: {"queries": []}, ProposedAnglesOut: {"angles": []}}
OPEN = {"type": "approximate"}
SWEDEN = {"type": "approximate", "country": "SE"}


def _answer(body: dict) -> httpx.Response:
    """A completed response whose text satisfies whichever schema was asked for."""
    name = body.get("text", {}).get("format", {}).get("name", "")
    payload = next((value for schema, value in ANSWERS.items() if schema.__name__ == name), {})
    return httpx.Response(200, json={
        "id": "resp_1", "object": "response", "created_at": 1, "status": "completed", "model": body["model"],
        "output": [{"type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
                    "content": [{"type": "output_text", "text": json.dumps(payload), "annotations": []}]}],
        "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        "usage": {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110,
                  "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}})


def _refused(status: int, param: str | None = None, code: str = "unsupported_parameter",
             kind: str = "invalid_request_error") -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": "refused", "type": kind, "param": param, "code": code}})


def _llm(handler: Callable[[dict], httpx.Response] = _answer, **settings: Any) -> tuple[OpenAILLM, list[dict]]:
    sent: list[dict] = []

    def record(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return handler(sent[-1])
    client = httpx.AsyncClient(transport=httpx.MockTransport(record))
    llm = OpenAILLM(Settings(openai_api_key=KEY, **settings), budget_eur=5.0, http_client=client)
    llm.retry_backoff_s = 0.0
    return llm, sent


def _search(llm: OpenAILLM, **options: Any) -> None:
    asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut, options=SearchOptions(**options)))


def _location(body: dict) -> dict | None:
    return body["tools"][0].get("user_location")


# ── the ladders ──────────────────────────────────────────────────────────────


def test_the_ladders_hold_current_models_in_order():
    assert STRONG_MODELS == ["gpt-6.1-sol", "gpt-6-sol", "gpt-5.6-terra", "gpt-5.4", "gpt-5.2"]
    assert FAST_MODELS == ["gpt-6-luna", "gpt-5.6-luna", "gpt-5.4-mini"]


def test_every_rung_the_locked_sdk_can_know_is_a_name_it_lists():
    """The gpt-6 names are newer than the locked SDK's list; every older rung must be spelt as the SDK spells it."""
    older = [model for model in STRONG_MODELS + FAST_MODELS if not model.startswith("gpt-6")]
    assert older and set(older) <= set(get_args(ChatModel))


# ── money errors ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("code, kind, word", [
    ("billing_not_active", "billing_not_active", "billing is not active"),
    ("api_key_spend_limit_exceeded", "insufficient_quota", "API key has reached its own spend limit"),
])
def test_a_new_money_code_is_one_attempt_fatal_and_says_what_to_do(code: str, kind: str, word: str):
    llm, sent = _llm(lambda body: _refused(429, code=code, kind=kind))
    with pytest.raises(LLMFatal) as caught:
        asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut))
    assert len(sent) == 1, "money is not retried"
    name, sentence = explain_openai_error(str(caught.value))
    assert name == "no_credit" and word in sentence and "will not help" in sentence


def test_the_key_check_reports_a_new_money_code_as_no_credit():
    def route(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": model, "object": "model", "created": 1, "owned_by": "system"}
                for model in (STRONG_MODELS[0], FAST_MODELS[0])]})
        return _refused(429, code="billing_not_active", kind="billing_not_active")
    client = httpx.AsyncClient(transport=httpx.MockTransport(route))
    report = asyncio.run(check_key(KEY, http_client=client))
    assert not report.ok and report.code == "no_credit" and "billing is not active" in report.message


# ── where a search is localised ──────────────────────────────────────────────


@pytest.mark.parametrize("country, sent_location", [("", OPEN), ("SE", SWEDEN)])
def test_a_search_always_says_where_it_is_and_names_the_country_it_has(country: str, sent_location: dict):
    llm, sent = _llm(model_strong="gpt-5.6-terra")
    _search(llm, country=country)
    assert _location(sent[0]) == sent_location


def test_the_preview_tool_says_where_it_is_too():
    def handler(body: dict) -> httpx.Response:
        if body["tools"][0]["type"] == "web_search":
            return _refused(400, "tools[0].type", "invalid_value")
        return _answer(body)
    llm, sent = _llm(handler, model_strong="gpt-5.4")
    _search(llm)
    assert sent[-1]["tools"][0]["type"] == "web_search_preview" and _location(sent[-1]) == OPEN


def test_a_server_that_refuses_the_bare_location_still_gets_a_searchs_country():
    def handler(body: dict) -> httpx.Response:
        if _location(body) == OPEN:
            return _refused(400, "tools[0].user_location")
        return _answer(body)
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra")
    _search(llm)
    assert [_location(body) for body in sent] == [OPEN, None]
    _search(llm, country="SE")
    assert _location(sent[-1]) == SWEDEN and len(sent) == 3
    assert asyncio.run(llm.describe())["dropped_extras"] == ["open_location"]


def test_a_server_that_refuses_a_country_gets_no_location_at_all():
    def handler(body: dict) -> httpx.Response:
        return _refused(400, "tools[0].user_location") if _location(body) else _answer(body)
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra")
    _search(llm, country="SE")
    _search(llm)
    assert [_location(body) for body in sent] == [SWEDEN, None, None]


# ── the service tier ─────────────────────────────────────────────────────────


def test_every_call_asks_for_the_standard_tier_by_name():
    llm, sent = _llm()
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut))
    _search(llm)
    asyncio.run(llm.agent("people.explore", "sys", "user", QuoteCheckOut, tools=[]))
    assert len(sent) == 3 and {body["service_tier"] for body in sent} == {"default"}


def test_a_server_that_refuses_the_service_tier_is_not_asked_for_it_again():
    def handler(body: dict) -> httpx.Response:
        return _refused(400, "service_tier") if "service_tier" in body else _answer(body)
    llm, sent = _llm(handler)
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut))
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut))
    assert ["service_tier" in body for body in sent] == [True, False, False]


def test_the_key_check_asks_once_more_without_a_refused_service_tier():
    sent: list[dict] = []

    def route(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": model, "object": "model", "created": 1, "owned_by": "system"}
                for model in (STRONG_MODELS[0], FAST_MODELS[0])]})
        sent.append(json.loads(request.content))
        return _refused(400, "service_tier") if "service_tier" in sent[-1] else _answer(sent[-1])
    client = httpx.AsyncClient(transport=httpx.MockTransport(route))
    report = asyncio.run(check_key(KEY, http_client=client))
    assert report.ok and [body.get("service_tier") for body in sent] == ["default", None]


# ── verbosity ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("seam, schema", [("replan.angles", ProposedAnglesOut), ("plan.followup", FollowupOut)])
def test_a_short_answer_seam_asks_to_be_terse_beside_its_schema(seam: str, schema: type):
    llm, sent = _llm()
    asyncio.run(llm.structured(seam, "sys", "user", schema))
    assert sent[0]["text"]["verbosity"] == "low" and sent[0]["text"]["format"]["name"] == schema.__name__
    assert "verbosity" not in sent[0], "the Responses API takes it under text"


def test_a_seam_that_copies_text_from_a_page_is_never_asked_to_be_terse():
    llm, sent = _llm()
    asyncio.run(llm.structured("signal.quote_check", "sys", "user", QuoteCheckOut))
    _search(llm)
    assert all("verbosity" not in body.get("text", {}) for body in sent)


def test_a_model_of_another_family_is_not_sent_verbosity():
    llm, sent = _llm(model_fast="gpt-4o")
    asyncio.run(llm.structured("plan.followup", "sys", "user", FollowupOut))
    assert "verbosity" not in sent[0]["text"]


def test_a_server_that_refuses_verbosity_still_gets_the_schema():
    def handler(body: dict) -> httpx.Response:
        return _refused(400, "text.verbosity") if "verbosity" in body.get("text", {}) else _answer(body)
    llm, sent = _llm(handler)
    asyncio.run(llm.structured("plan.followup", "sys", "user", FollowupOut))
    assert len(sent) == 2 and "verbosity" not in sent[1]["text"] and sent[1]["text"]["format"]["strict"] is True


def test_the_retry_bound_covers_every_new_extra_being_refused_in_one_call():
    """An account with only the last strong model, whose server refuses everything optional: one request per missing
    rung, one per refused extra, then the one that works."""
    last = STRONG_MODELS[-1]
    refused = ["include", "filters", "user_location", "service_tier", "prompt_cache_key"]

    def handler(body: dict) -> httpx.Response:
        if body["model"] != last:
            return _refused(404, code="model_not_found")
        for name in refused:
            if name in body or any(name in tool for tool in body["tools"]):
                return _refused(400, name)
        return _answer(body)
    llm, sent = _llm(handler)
    _search(llm, country="SE", allowed_domains=["registry.example"])
    assert len(sent) == len(STRONG_MODELS) - 1 + len(refused) + 1 and sent[-1]["model"] == last


# ── the settings an operator can set ─────────────────────────────────────────


def _settings(monkeypatch: pytest.MonkeyPatch, tmp_path, **env: str) -> Settings:
    merged = {"PHIUTO_DATA_DIR": str(tmp_path), **env}
    monkeypatch.setattr(config, "load_env", lambda: dict(merged))
    return config.get_settings()


@pytest.mark.parametrize("name, field, raw, value", [
    ("PHIUTO_COMPANY_CONCURRENCY", "company_concurrency", "", 6),
    ("PHIUTO_COMPANY_CONCURRENCY", "company_concurrency", "2", 2),
    ("PHIUTO_COMPANY_CONCURRENCY", "company_concurrency", "0", 1),
    ("PHIUTO_COMPANY_CONCURRENCY", "company_concurrency", "500", 12),
    ("PHIUTO_LLM_CONCURRENCY", "llm_concurrency", "3", 3),
    ("PHIUTO_LLM_CONCURRENCY", "llm_concurrency", "-4", 1),
    ("PHIUTO_LLM_CONCURRENCY", "llm_concurrency", "500", 16),
    ("PHIUTO_FETCH_CONCURRENCY", "fetch_concurrency", "8", 8),
    ("PHIUTO_FETCH_CONCURRENCY", "fetch_concurrency", "0", 1),
    ("PHIUTO_FETCH_CONCURRENCY", "fetch_concurrency", "500", 32),
    ("PHIUTO_CACHE_TTL_HOURS", "cache_ttl_hours", "", 24.0),
    ("PHIUTO_CACHE_TTL_HOURS", "cache_ttl_hours", "6", 6.0),
    ("PHIUTO_CACHE_TTL_HOURS", "cache_ttl_hours", "0", 1.0),
    ("PHIUTO_CACHE_TTL_HOURS", "cache_ttl_hours", "720", 24.0),
    ("PHIUTO_N_LEADS", "default_n_leads", "0", 1),
    ("PHIUTO_N_LEADS", "default_n_leads", "5000", 50),
    ("PHIUTO_BUDGET_EUR", "budget_eur", "-3", 0.0),
    ("PHIUTO_BUDGET_EUR", "budget_eur", "1e9", 100.0),
    ("PHIUTO_MAX_MINUTES", "max_minutes", "-3", 0.0),
    ("PHIUTO_MAX_MINUTES", "max_minutes", "1e9", 240.0),
])
def test_a_number_from_the_environment_is_read_inside_its_bounds(monkeypatch, tmp_path, name, field, raw, value):
    assert getattr(_settings(monkeypatch, tmp_path, **{name: raw}), field) == value


@pytest.mark.parametrize("mode", ["hosted", "public"])
def test_a_services_ceilings_still_beat_the_environments_run_envelope(monkeypatch, tmp_path, mode: str):
    base = _settings(monkeypatch, tmp_path, PHIUTO_BUDGET_EUR="90", PHIUTO_MAX_MINUTES="200",
                     PHIUTO_COMPANY_CONCURRENCY="2")
    hosting = Hosting(mode=mode, public_url="https://app.phiuto.example", contact_url="https://app.phiuto.example/bot")
    run = run_settings(base, hosting, tmp_path)
    assert (run.budget_eur, run.max_minutes) == (hosting.max_budget_eur, hosting.max_minutes)
    assert run.company_concurrency == 2


# ── what the env examples tell an operator ───────────────────────────────────


@pytest.mark.parametrize("name", [".env.example", "deploy/hosted.env.example", "deploy/public.env.example"])
def test_no_line_of_an_env_example_carries_a_trailing_comment(name: str):
    """``.env`` is read without stripping one: uncommented, ``PHIUTO_DATA_DIR=   # ...`` made the comment the folder."""
    lines = (config.BACKEND_DIR / name).read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if re.match(r"(# )?[A-Z][A-Z0-9_]+=\S*\s+#", line)] == []


def test_every_setting_the_code_reads_is_explained_where_an_operator_looks():
    """Eight limits and switches were in no example, README or guide: nobody could tune or switch off what they could
    not know of."""
    read = {name for path in (config.BACKEND_DIR / "phiuto").rglob("*.py")
            for name in re.findall(r"""["'](PHIUTO_[A-Z0-9_]+)["']""", path.read_text(encoding="utf-8"))}
    explained = " ".join((config.BACKEND_DIR / name).read_text(encoding="utf-8") for name in (
        ".env.example", "deploy/hosted.env.example", "deploy/public.env.example", "deploy/compose.env.example",
        "README.md", "DEPLOY.md"))
    assert len(read) > 100
    assert sorted(name for name in read if not re.search(rf"\b{name}\b", explained)) == []


def test_the_local_env_example_names_the_models_the_engine_starts_on():
    text = (config.BACKEND_DIR / ".env.example").read_text(encoding="utf-8")
    assert f"# PHIUTO_MODEL={STRONG_MODELS[0]}\n" in text and f"# PHIUTO_MODEL_FAST={FAST_MODELS[0]}\n" in text
    assert "OPENAI_API_KEY must\n# NOT be set" not in text, "hosted mode requires the operator's key"
