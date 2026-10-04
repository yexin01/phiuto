"""The OpenAI wire contract, checked against the real installed SDK with a fake HTTP layer.

No key and no network: the requests this module sends and the payloads it must parse
are exercised through ``openai.AsyncOpenAI`` itself, so an SDK or API shape change
fails here rather than in front of a seller.
"""

import asyncio
import json
import logging

import httpx
import openai
import pytest

from phiuto.config import Settings
from phiuto.config import FAST_MODELS, STRONG_MODELS, price_for
from phiuto.hosting import OPENAI_BASE_URL
from phiuto.llm import BudgetExceeded, LLMUnavailable, OpenAILLM, SearchOptions, ToolSpec
from phiuto.schemas import CandidatesOut, PersonMentionsOut, QuoteCheckOut

FIRST, SECOND = STRONG_MODELS[0], STRONG_MODELS[1]


def _response(model: str, text: str, *, search: bool = False) -> dict:
    output = []
    if search:
        output.append({"type": "web_search_call", "id": "ws_1", "status": "completed",
                       "action": {"type": "search", "query": "manufacturers in Sweden"}})
    annotations = [{"type": "url_citation", "start_index": 0, "end_index": 5, "title": "A list",
                    "url": "https://branschnytt.example/lista?utm_source=openai"}] if search else []
    output.append({"type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
                   "content": [{"type": "output_text", "text": text, "annotations": annotations}]})
    return {"id": "resp_1", "object": "response", "created_at": 1, "status": "completed", "model": model,
            "output": output, "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200,
                      "input_tokens_details": {"cached_tokens": 0},
                      "output_tokens_details": {"reasoning_tokens": 0}}}


def _llm(handler, **settings) -> tuple[OpenAILLM, list[dict]]:
    sent: list[dict] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return handler(sent[-1])
    client = httpx.AsyncClient(transport=httpx.MockTransport(wrapped))
    s = Settings(openai_api_key="sk-test", **settings)
    return OpenAILLM(s, budget_eur=1.0, http_client=client), sent


def test_structured_output_round_trip_and_metering():
    payload = json.dumps({"supported": True, "quote": "Vi är 180 anställda.", "date": ""})
    llm, sent = _llm(lambda body: httpx.Response(200, json=_response(body["model"], payload)), model_fast="gpt-5-mini")
    out = asyncio.run(llm.structured("signal.quote_check", "sys", "user", QuoteCheckOut, tier="fast"))
    assert out.supported and out.quote == "Vi är 180 anställda."
    body = sent[0]
    assert body["model"] == "gpt-5-mini" and body["instructions"] == "sys" and body["input"] == "user"
    fmt = body["text"]["format"]
    assert fmt["type"] == "json_schema" and fmt["strict"] is True          # strict structured output
    assert set(fmt["schema"]["required"]) == {"supported", "quote", "date"}
    assert body["reasoning"] == {"effort": "low"}
    line = llm.meter.lines["signal.quote_check"]
    assert (line.calls, line.input_tokens, line.output_tokens, line.searches) == (1, 1000, 200, 0)
    assert 0 < llm.meter.total_eur < 0.01


def test_every_llm_facing_schema_is_accepted_by_the_sdk_in_strict_mode():
    """Strict mode rejects defaults and optional fields at request-build time — catch that here."""
    from openai.lib._pydantic import to_strict_json_schema

    import phiuto.schemas as schemas
    for name in ("ProductModelOut", "CandidatesOut", "CompanyAssessmentOut", "PeopleOut", "ResearchOut",
                 "PersonMentionsOut", "QuoteCheckOut", "ApproachOut"):
        schema = to_strict_json_schema(getattr(schemas, name))
        assert schema["additionalProperties"] is False, name
        assert set(schema["required"]) == set(schema["properties"]), f"{name}: every field must be required"


def test_search_is_localised_filtered_and_asks_for_every_consulted_source():
    text = json.dumps({"candidates": [{"name": "Hallsta Verkstad AB", "website": "https://hallsta-verkstad.example",
                                       "why_candidate": "manufacturer", "source_url": "https://branschnytt.example/lista"}]})

    def handler(body: dict) -> httpx.Response:
        resp = _response(body["model"], text, search=True)
        # the API reports what the search CONSULTED, beyond what the answer cites
        resp["output"][0]["action"]["sources"] = [{"type": "url", "url": "https://branschnytt.example/lista"},
                                                  {"type": "url", "url": "https://forening.example/medlemmar?utm_medium=x"}]
        resp["output"].insert(1, {"type": "web_search_call", "id": "ws_2", "status": "completed",
                                  "action": {"type": "open_page", "url": "https://forening.example/om"}})
        return httpx.Response(200, json=resp)
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra")
    options = SearchOptions(context="medium", country="SE", blocked_domains=["linkedin.com"], effort="medium")
    out, hits = asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut, options=options))
    assert out.candidates[0].name == "Hallsta Verkstad AB"
    body = sent[0]
    # no ``filters.blocked_domains`` (ledger Ruling 60): the pinned SDK's Filters has allowed_domains only, and the
    # deny-list is enforced after the search, by seed._accept and the gateway
    assert body["tools"] == [{"type": "web_search", "search_context_size": "medium",
                              "user_location": {"type": "approximate", "country": "SE"}}]
    assert body["include"] == ["web_search_call.action.sources"] and body["reasoning"] == {"effort": "medium"}
    by_url = {h.url: h.cited for h in hits}
    assert by_url == {"https://branschnytt.example/lista": True,                 # cited (tracking stripped)
                      "https://forening.example/medlemmar": False,               # consulted only
                      "https://forening.example/om": False}                      # opened by the agentic search
    assert llm.meter.lines["seed.search"].searches == 2


def _param_error(message: str, param: str | None, code: str | None = "unknown_parameter") -> httpx.Response:
    """A 400 in the live shape: the API names the parameter it refused in ``param``, which is what a degrade reads
    (L1 REVISION 4) — never the message, which can quote what was sent."""
    return httpx.Response(400, json={"error": {"message": message, "type": "invalid_request_error", "param": param,
                                               "code": code}})


def test_a_rejected_optional_extra_is_dropped_for_the_run_not_fatal():
    """None of the tuning knobs could be tried live, so each one must be safe to lose."""
    def handler(body: dict) -> httpx.Response:
        tool = (body.get("tools") or [{}])[0]
        if "include" in body:
            return _param_error("Unknown include value: web_search_call.action.sources", "include", "invalid_value")
        if "filters" in tool:
            return _param_error("Unknown parameter: 'tools[0].filters.allowed_domains'.", "tools[0].filters.allowed_domains")
        if "user_location" in tool:
            return _param_error("user_location is not supported with this model", "tools[0].user_location",
                                "unsupported_parameter")
        return httpx.Response(200, json=_response(body["model"], json.dumps({"candidates": []}), search=True))
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra")
    options = SearchOptions(country="SE", allowed_domains=["linkedin.com"])
    asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut, options=options))
    assert len(sent) == 4 and sent[-1]["tools"] == [{"type": "web_search", "search_context_size": "low"}]
    asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut, options=options))
    assert len(sent) == 5                                                # remembered: no second round of failures
    assert asyncio.run(llm.describe())["dropped_extras"] == ["filters", "include_sources", "user_location"]


def test_the_legacy_preview_tool_never_receives_domain_filters():
    def handler(body: dict) -> httpx.Response:
        tool = body["tools"][0]
        if tool["type"] == "web_search":
            return _param_error("Invalid value: 'web_search'. Supported values are: 'web_search_preview'",
                                "tools[0].type", "invalid_value")
        assert "filters" not in tool, "web_search_preview rejects filters"
        return httpx.Response(200, json=_response(body["model"], json.dumps({"candidates": []}), search=True))
    llm, sent = _llm(handler, model_strong="gpt-5.4")
    asyncio.run(llm.search("s", "sys", "user", CandidatesOut, options=SearchOptions(country="SE", allowed_domains=["linkedin.com"])))
    assert sent[-1]["tools"][0]["type"] == "web_search_preview" and sent[-1]["tools"][0]["user_location"]["country"] == "SE"


def _fn_call(call_id: str, url: str) -> dict:
    return {"type": "function_call", "id": "fc_" + call_id, "call_id": call_id, "name": "fetch_page",
            "arguments": json.dumps({"url": url}), "status": "completed"}


def test_the_agent_loop_round_trips_function_calls_through_our_handler():
    """Function calling: the model asks, OUR code fetches, the result goes back by call_id."""
    answer = json.dumps({"mentions": [{"name": "Ylva Påhittad", "title": "Hållbarhetschef", "url": "https://v.example/p",
                                       "quote": "Ylva Påhittad — Hållbarhetschef", "date": ""}]})

    def handler(body: dict) -> httpx.Response:
        resp = _response(body["model"], answer)
        if isinstance(body["input"], str):                                       # round 1: the model wants two pages
            resp["output"] = [_fn_call("c1", "https://v.example/org"), _fn_call("c2", "https://www.linkedin.com/in/x")]
        resp["id"] = f"resp_{len(opened)}"
        return httpx.Response(200, json=resp)
    opened: list[str] = []

    async def fetch_page(args: dict) -> str:
        opened.append(args["url"])
        if "linkedin" in args["url"]:
            raise RuntimeError("deny-listed host")                               # a tool failure is data, not a crash
        return "TEXT: Ylva Påhittad — Hållbarhetschef"
    spec = ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                    "properties": {"url": {"type": "string"}}}, fetch_page)
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra")
    out, _hits = asyncio.run(llm.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec],
                                       options=SearchOptions(country="SE"), max_rounds=4))
    assert out.mentions[0].name == "Ylva Påhittad" and opened == ["https://v.example/org", "https://www.linkedin.com/in/x"]
    first, second = sent
    assert {t["type"] for t in first["tools"]} == {"web_search", "function"}
    fn = next(t for t in first["tools"] if t["type"] == "function")
    assert fn["name"] == "fetch_page" and fn["strict"] is True
    # Stateless by default (docs/adr/0011): nothing is kept in the key owner's OpenAI project, so the
    # loop replays its own transcript instead of pointing at a stored response.
    assert first["store"] is False and second["store"] is False and "previous_response_id" not in second
    assert "reasoning.encrypted_content" in first["include"] and "web_search_call.action.sources" in first["include"]
    replay = second["input"]
    assert replay[0] == {"role": "user", "content": "user"}
    assert [(i["type"], i["call_id"]) for i in replay[1:3]] == [("function_call", "c1"), ("function_call", "c2")]
    assert all("parsed_arguments" not in item for item in replay)                # the SDK's client-side field never goes back
    assert replay[3:] == [{"type": "function_call_output", "call_id": "c1", "output": "TEXT: Ylva Påhittad — Hållbarhetschef"},
                          {"type": "function_call_output", "call_id": "c2", "output": "ERROR: RuntimeError: deny-listed host"}]
    assert llm.meter.lines["people.explore"].calls == 2


def test_a_rejected_stateless_replay_falls_back_to_stored_state_for_the_rest_of_the_run():
    """A privacy preference must never cost a run: if the account refuses the replayed transcript,
    the loop starts again on stored conversation state — the documented pattern."""
    answer = json.dumps({"mentions": []})

    def handler(body: dict) -> httpx.Response:
        if body["store"] is False and isinstance(body["input"], list):
            # the refusal of the replay ITSELF — the only kind of 400 that may flip the run (L1 REVISION 3)
            return _param_error("Item with id 'rs_1' not found. Items are not persisted when `store` is set to false. "
                                "Try again with `store` set to true, or remove this item from your input.", "input", None)
        resp = _response(body["model"], answer)
        if isinstance(body["input"], str):
            resp["output"] = [_fn_call("c1", "https://v.example/org")]
        resp["id"] = "resp_stored" if body["store"] else "resp_stateless"
        return httpx.Response(200, json=resp)

    async def fetch_page(args: dict) -> str:
        return "nothing"
    spec = ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                    "properties": {"url": {"type": "string"}}}, fetch_page)
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra")
    out, _hits = asyncio.run(llm.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec], max_rounds=3))
    assert out.mentions == []
    assert [b["store"] for b in sent] == [False, False, True, True]              # round 1, refused replay, restart, round 2
    assert sent[-1]["previous_response_id"] == "resp_stored"
    assert sent[-1]["input"] == [{"type": "function_call_output", "call_id": "c1", "output": "nothing"}]
    assert "include" not in sent[-1] or "reasoning.encrypted_content" not in sent[-1]["include"]


def test_every_request_is_unstored_capped_and_carries_the_end_user_identifier():
    payload = json.dumps({"supported": False, "quote": "", "date": ""})
    llm, sent = _llm(lambda body: httpx.Response(200, json=_response(body["model"], payload)),
                     model_fast="gpt-5.6-luna", extra={"safety_identifier": "a" * 80})
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast"))
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast", max_output_tokens=90_000))
    assert [b["store"] for b in sent] == [False, False]
    assert [b["max_output_tokens"] for b in sent] == [8_000, 90_000]              # a default ceiling, and a seam that asked for more
    assert sent[0]["safety_identifier"] == "a" * 64                               # OpenAI's limit; never the raw user id
    assert "user" not in sent[0]


def test_a_file_the_seller_uploaded_goes_inline_and_is_never_left_in_the_files_api():
    payload = json.dumps({"supported": True, "quote": "q", "date": ""})
    llm, sent = _llm(lambda body: httpx.Response(200, json=_response(body["model"], payload)), model_fast="gpt-5.6-luna")
    message = [{"role": "user", "content": [
        {"type": "input_file", "filename": "deck.pdf", "file_data": "data:application/pdf;base64,JVBERi0="},
        {"type": "input_text", "text": "Transcribe."}]}]
    asyncio.run(llm.structured("doc.transcribe", "sys", message, QuoteCheckOut, tier="fast"))
    assert sent[0]["input"] == message and sent[0]["store"] is False
    assert "file_id" not in json.dumps(sent[0]) and "file_url" not in json.dumps(sent[0])


def test_a_truncated_answer_says_so_instead_of_blaming_a_refusal():
    def handler(body: dict) -> httpx.Response:
        resp = _response(body["model"], '{"supported": tr')
        resp["status"], resp["incomplete_details"] = "incomplete", {"reason": "max_output_tokens"}
        return httpx.Response(200, json=resp)
    llm, _sent = _llm(handler, model_fast="gpt-5.6-luna")
    # the SDK parses inside the call, so a truncated answer arrives as a schema error — it must end
    # as a plain seam failure, and the tokens it burned must still reach the meter
    with pytest.raises(LLMUnavailable, match="cut off or was not valid JSON"):
        asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast"))
    assert llm.meter.lines["s"].output_tokens == 8_000 and llm.meter.lines["s"].est_eur > 0
    # a truncated PDF transcription: the file it read is charged too, by the same page rule the
    # pre-flight budget check uses — here ~120 KB of PDF, so three pages of 3,000 tokens
    pdf = [{"role": "user", "content": [
        {"type": "input_file", "filename": "deck.pdf", "file_data": "data:application/pdf;base64," + "A" * 160_000},
        {"type": "input_text", "text": "Transcribe."}]}]
    with pytest.raises(LLMUnavailable):
        asyncio.run(llm.structured("doc.transcribe", "sys", pdf, QuoteCheckOut, tier="fast"))
    assert llm.meter.lines["doc.transcribe"].input_tokens >= 9_000


def test_the_meter_applies_the_long_context_and_cache_write_rules_and_never_underprices_a_pro_model():
    assert price_for("gpt-5.6") == (4.0, 0.4, 20.0)                              # the alias is sol, not "gpt-5"
    assert price_for("gpt-5.4-pro-2026-03-05") == (30.0, 30.0, 180.0)
    assert price_for("gpt-7-pro") == (30.0, 30.0, 180.0)                         # an unknown pro model is not a base-family row
    payload = json.dumps({"supported": False, "quote": "", "date": ""})

    def handler(body: dict) -> httpx.Response:
        resp = _response(body["model"], payload)
        resp["usage"].update({"input_tokens": 300_000, "output_tokens": 1_000})
        resp["usage"]["input_tokens_details"] = {"cached_tokens": 100_000, "cache_write_tokens": 50_000}
        return httpx.Response(200, json=resp)
    llm, _sent = _llm(handler, model_fast="gpt-5.6-luna")
    llm.meter.budget_eur = 100.0
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast"))
    # over 272K input: 2x input and cached, 1.5x output; the 50K cache write at 1.25x the (doubled) input rate
    expected_usd = (150_000 * 0.4 + 50_000 * 0.4 * 1.25 + 100_000 * 0.04 + 1_000 * 1.8) / 1e6
    assert abs(llm.meter.lines["s"].est_eur - round(expected_usd * 0.92, 5)) < 1e-9


def test_a_specialist_can_run_on_the_fast_tier_with_its_provider_searches_capped():
    """Without ``max_tool_calls`` one round may search as often as it likes and the meter learns the
    cost only afterwards; without ``tier`` every specialist pays the strong model's price."""
    answer = json.dumps({"mentions": []})

    def handler(body: dict) -> httpx.Response:
        resp = _response(body["model"], answer)
        if isinstance(body["input"], str):
            resp["output"] = [_fn_call("c1", "https://v.example/team")]
        return httpx.Response(200, json=resp)

    async def fetch_page(args: dict) -> str:
        return "nothing"
    spec = ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                    "properties": {"url": {"type": "string"}}}, fetch_page)
    llm, sent = _llm(handler, model_strong="gpt-5.6-terra", model_fast="gpt-5.6-luna")
    asyncio.run(llm.agent("strategy.buyers", "sys", "user", PersonMentionsOut, tools=[spec],
                          options=SearchOptions(country="SE"), max_rounds=1, tier="fast", max_tool_calls=4))
    first, last = sent
    assert first["model"] == "gpt-5.6-luna" and first["max_tool_calls"] == 4
    assert last["tool_choice"] == "none" and "max_tool_calls" not in last        # the forced round has no provider tool to cap
    assert llm.meter.lines["strategy.buyers"].model == "gpt-5.6-luna"
    # a function-only loop (the free-search pattern: options=None) has no provider tool either
    llm2, sent2 = _llm(handler, model_strong="gpt-5.6-terra")
    asyncio.run(llm2.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec], max_rounds=1, max_tool_calls=4))
    assert "max_tool_calls" not in sent2[0]


def test_the_agent_loop_is_bounded_and_forces_an_answer_on_the_last_round():
    def handler(body: dict) -> httpx.Response:
        resp = _response(body["model"], json.dumps({"mentions": []}))
        if body.get("tool_choice") != "none":
            resp["output"] = [_fn_call(f"c{len(rounds)}", "https://v.example/loop")]   # a model that never stops asking
        rounds.append(body)
        return httpx.Response(200, json=resp)
    rounds: list[dict] = []

    async def fetch_page(args: dict) -> str:
        return "nothing here"
    spec = ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                    "properties": {"url": {"type": "string"}}}, fetch_page)
    llm, _sent = _llm(handler, model_strong="gpt-5.6-terra")
    out, _hits = asyncio.run(llm.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec], max_rounds=3))
    assert out.mentions == [] and len(rounds) == 4 and rounds[-1]["tool_choice"] == "none"
    assert all(t["type"] != "web_search" for t in rounds[-1].get("tools", []))   # the forced round cannot search either


def test_deep_search_runs_in_the_background_and_is_polled_to_completion():
    notes = "Found Norrland Trä AB, https://norrland-tra.example, a sawmill."
    structured = json.dumps({"candidates": [{"name": "Norrland Trä AB", "website": "https://norrland-tra.example",
                                             "why_candidate": "sawmill", "source_url": ""}]})
    polls: list[str] = []

    def transport(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":                                              # responses.retrieve(id)
            polls.append(request.url.path)
            done = len(polls) >= 2
            body = _response("gpt-5.6-terra", notes if done else "", search=done)
            body.update(id="resp_bg", status="completed" if done else "in_progress")
            return httpx.Response(200, json=body)
        body = json.loads(request.content)
        created.append(body)
        if body.get("background"):
            queued = _response(body["model"], "")
            queued.update(id="resp_bg", status="queued", output=[])
            return httpx.Response(200, json=queued)
        return httpx.Response(200, json=_response(body["model"], structured))
    created: list[dict] = []
    llm = OpenAILLM(Settings(openai_api_key="sk-test", model_strong="gpt-5.6-terra", model_fast="gpt-5.6-luna"),
                    budget_eur=5.0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(transport)))
    llm.poll_interval_s = 0.0
    out, _hits = asyncio.run(llm.deep_search("seed.deep", "sys", "user", CandidatesOut, options=SearchOptions(country="SE"),
                                             max_tool_calls=40, max_wait_s=30))
    assert out.candidates[0].name == "Norrland Trä AB" and polls == ["/v1/responses/resp_bg"] * 2
    bg = created[0]
    assert bg["background"] is True and bg["max_tool_calls"] == 40 and bg["reasoning"] == {"effort": "high"}
    assert bg["tools"][0]["return_token_budget"] == "unlimited" and "max_wait_s" not in bg
    assert "text" not in bg or bg["text"].get("format", {}).get("type") != "json_schema"   # prose first, structured after
    # the one exception to store=false, and the reason the thorough search can complete at all: an
    # unstored background response cannot be retrieved by id, so polling it 400s or 404s for ever
    assert bg["store"] is True, "a background response must be retained to be retrievable"
    assert created[1]["store"] is False, "…and only that request: the structuring call is unstored"


def test_a_background_request_is_stored_and_every_other_request_is_not():
    """The same rule from the other side: only ``background`` flips ``store``, and it flips it for
    that request alone — nothing about the run's own stateless/stored setting changes."""
    payload = json.dumps({"supported": False, "quote": "", "date": ""})
    llm, sent = _llm(lambda body: httpx.Response(200, json=_response(body["model"], payload)), model_fast="gpt-5.6-luna")
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast"))
    asyncio.run(llm._request("s", "fast", system="sys", input="user", background=True))   # noqa: SLF001
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast"))
    assert [b["store"] for b in sent] == [False, True, False]
    assert llm._store is False, "the run's own preference is untouched"      # noqa: SLF001


def test_the_meter_prices_by_the_model_that_answered_and_never_underestimates():
    assert price_for("gpt-5.6-terra-2026-08-01") == (2.0, 0.2, 12.0)             # a dated snapshot prices as its family
    assert price_for("gpt-5.4-mini") == (0.75, 0.075, 4.5)                       # longest prefix, not "gpt-5.4"
    assert price_for("some-model-from-next-year") == (10.0, 1.0, 50.0)           # unknown → the expensive row
    payload = json.dumps({"supported": False, "quote": "", "date": ""})

    def handler(body: dict) -> httpx.Response:
        resp = _response(body["model"], payload)
        resp["usage"]["input_tokens_details"]["cached_tokens"] = 800             # 800 of the 1000 input tokens were cached
        return httpx.Response(200, json=resp)
    llm, _sent = _llm(handler, model_fast="gpt-5.6-luna")
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast"))
    line = llm.meter.lines["s"]
    expected_usd = (200 * 0.2 + 800 * 0.02 + 200 * 1.2) / 1e6
    assert line.model == "gpt-5.6-luna" and line.cached_tokens == 800
    assert abs(line.est_eur - round(expected_usd * 0.92, 5)) < 1e-9


def test_a_model_the_account_lacks_costs_one_failed_call_not_a_failed_run():
    def handler(body: dict) -> httpx.Response:
        if body["model"] == FIRST:
            return httpx.Response(404, json={"error": {"message": f"The model `{FIRST}` does not exist", "type": "invalid_request_error",
                                                       "code": "model_not_found"}})
        return httpx.Response(200, json=_response(body["model"], json.dumps({"supported": False, "quote": "", "date": ""})))
    llm, sent = _llm(handler)
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="strong"))
    assert [b["model"] for b in sent] == [FIRST, SECOND]
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="strong"))
    assert sent[-1]["model"] == SECOND                                       # remembered, not retried


def test_unsupported_reasoning_and_the_legacy_search_tool_name_are_recovered_from():
    def handler(body: dict) -> httpx.Response:
        if "reasoning" in body:
            return _param_error("Unsupported parameter: 'reasoning.effort'", "reasoning.effort", "unsupported_parameter")
        if body.get("tools") and body["tools"][0]["type"] == "web_search":
            return _param_error("Invalid value: 'web_search'. Supported: 'web_search_preview'", "tools[0].type",
                                "invalid_value")
        return httpx.Response(200, json=_response(body["model"], json.dumps({"candidates": []}), search=True))
    llm, sent = _llm(handler, model_strong="gpt-5.4")
    out, _hits = asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut))
    assert out.candidates == [] and sent[-1]["tools"][0]["type"] == "web_search_preview" and "reasoning" not in sent[-1]


def test_a_rejected_key_is_reported_plainly():
    llm, _sent = _llm(lambda body: httpx.Response(401, json={"error": {"message": "Incorrect API key", "type": "invalid_request_error"}}))
    with pytest.raises(LLMUnavailable, match="rejected the API key"):
        asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut))


def test_the_budget_ceiling_stops_the_next_call_before_it_is_sent():
    llm, sent = _llm(lambda body: httpx.Response(200, json=_response(body["model"], json.dumps({"supported": False, "quote": "", "date": ""}))))
    llm.meter.budget_eur = 0.0001
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut))
    with pytest.raises(BudgetExceeded):
        asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut))
    assert len(sent) == 1


def test_no_key_is_a_clear_error_not_a_stack_trace():
    with pytest.raises(LLMUnavailable, match="OPENAI_API_KEY"):
        OpenAILLM(Settings(openai_api_key=""), budget_eur=1.0)


def test_a_403_about_model_access_falls_back_instead_of_blaming_the_key():
    def handler(body: dict) -> httpx.Response:
        if body["model"] == FIRST:
            return httpx.Response(403, json={"error": {"message": f"Project does not have access to model {FIRST}", "type": "invalid_request_error"}})
        return httpx.Response(200, json=_response(body["model"], json.dumps({"supported": False, "quote": "", "date": ""})))
    llm, sent = _llm(handler)
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="strong"))
    assert [b["model"] for b in sent] == [FIRST, SECOND]


def test_if_search_and_strict_output_cannot_share_a_request_the_run_does_not_die():
    """The likeliest first-live-run failure: recovered in two steps instead of losing the run."""
    notes = "I found Hallsta Verkstad AB, website https://hallsta-verkstad.example, a manufacturer."
    structured = json.dumps({"candidates": [{"name": "Hallsta Verkstad AB", "website": "https://hallsta-verkstad.example",
                                             "why_candidate": "manufacturer", "source_url": ""}]})

    def handler(body: dict) -> httpx.Response:
        has_tools, has_schema = bool(body.get("tools")), body.get("text", {}).get("format", {}).get("type") == "json_schema"
        if has_tools and has_schema:
            return httpx.Response(400, json={"error": {"message": "Structured outputs are not supported with this tool.", "type": "invalid_request_error"}})
        return httpx.Response(200, json=_response(body["model"], notes if has_tools else structured, search=has_tools))
    llm, sent = _llm(handler, model_strong="gpt-5.4", model_fast="gpt-5-mini")
    out, hits = asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut))
    assert out.candidates[0].name == "Hallsta Verkstad AB" and hits            # citations survive the detour
    assert [bool(b.get("tools")) for b in sent] == [True, True, False]        # rejected → search → structure
    assert set(llm.meter.lines) == {"seed.search", "seed.search.structure"}   # both steps metered


def test_closing_the_llm_closes_the_client_that_holds_the_key():
    """The AsyncOpenAI client holds the client's key and its pool of sockets to the provider. Nothing
    closed it, for any run or transcription, so both outlived the run that authorised the key."""
    payload = json.dumps({"supported": False, "quote": "", "date": ""})
    llm, _sent = _llm(lambda body: httpx.Response(200, json=_response(body["model"], payload)), model_fast="gpt-5.6-luna")
    asyncio.run(llm.structured("s", "sys", "user", QuoteCheckOut, tier="fast"))
    assert llm._client.is_closed() is False                                   # noqa: SLF001
    asyncio.run(llm.aclose())
    assert llm._client.is_closed() is True                                    # noqa: SLF001


def test_the_client_that_carries_the_key_ignores_environment_proxy_variables(monkeypatch):
    """This is the client that holds the CLIENT's own key and sends every prompt — a prospect's
    name, a page's text — to the provider. httpx trusts the environment by default, so an
    HTTPS_PROXY/HTTP_PROXY/ALL_PROXY anywhere in the process would route all of it through an
    endpoint the operator chose, TLS terminated there. ``hosting.load_hosting`` refuses those
    variables in hosted mode; this is the half that does not depend on that enumeration being
    complete, and it is the same choice ``keycheck.check_key`` makes."""
    import openai

    monkeypatch.setenv("HTTPS_PROXY", "http://intercept.phiuto.example:8080")
    monkeypatch.setenv("ALL_PROXY", "http://intercept.phiuto.example:8080")
    built: list[httpx.AsyncClient] = []
    real = openai.AsyncOpenAI

    def spy(**kwargs):
        built.append(kwargs["http_client"])
        # swapped for a fake layer: this proves what the engine ASKED for, without a network
        return real(**{**kwargs, "http_client": httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=_response(FIRST, "{}"))))})

    monkeypatch.setattr(openai, "AsyncOpenAI", spy)
    llm = OpenAILLM(Settings(openai_api_key="sk-test"), budget_eur=1.0)
    assert built and built[0] is not None, "the engine let the SDK build its own environment-trusting client"
    assert built[0].trust_env is False and not built[0]._mounts                # noqa: SLF001
    asyncio.run(built[0].aclose())
    asyncio.run(llm.aclose())


def test_the_environment_cannot_choose_which_endpoint_the_key_and_the_prompts_are_sent_to(monkeypatch):
    """``trust_env=False`` closes the route; this closes the destination. Left to itself the SDK
    reads ``OPENAI_BASE_URL`` from the environment (openai/_client.py) and addresses that endpoint
    outright — no proxy involved, so no httpx setting reaches it, and the client's own key and every
    prompt go there. ``hosting.load_hosting`` refuses the variable in hosted mode; LOCAL mode does
    not, and an enumeration of names is never the only defence. A caller may still choose another
    endpoint in CODE — what must not choose it is the environment."""
    monkeypatch.setenv("OPENAI_BASE_URL", "https://attacker.phiuto.example/v1")
    addressed: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        addressed.append(request.url)
        return httpx.Response(200, json=_response(FIRST, json.dumps({"supported": True, "quote": "", "date": ""})))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    llm = OpenAILLM(Settings(openai_api_key="sk-test"), budget_eur=1.0, http_client=client)
    assert str(llm._client.base_url) == "https://api.openai.com/v1/"           # noqa: SLF001
    asyncio.run(llm.structured("signal.quote_check", "sys", "user", QuoteCheckOut, tier="fast"))
    assert addressed and addressed[0].host == "api.openai.com", addressed
    asyncio.run(llm.aclose())

    # the constant really is what the SDK itself would have used, with nothing in the environment
    monkeypatch.delenv("OPENAI_BASE_URL")
    sdk_default = openai.AsyncOpenAI(api_key="sk-test", http_client=httpx.AsyncClient())
    assert str(sdk_default.base_url).rstrip("/") == OPENAI_BASE_URL
    asyncio.run(sdk_default.close())

    # and a caller in code may still point it elsewhere: a test, or a future Azure decision
    elsewhere = OpenAILLM(Settings(openai_api_key="sk-test"), budget_eur=1.0,
                          http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                          base_url="https://chosen-in-code.phiuto.example/v1")
    assert str(elsewhere._client.base_url) == "https://chosen-in-code.phiuto.example/v1/"   # noqa: SLF001
    asyncio.run(elsewhere.aclose())


def test_a_provider_refusal_is_logged_as_its_type_and_never_as_the_text_it_quotes(caplog):
    """A 400 from the Responses API quotes the input it refused, which can be a prospect's name or a
    page's text. WARNING is the level the shipped server runs at, and neither the container log nor
    the event ledger is erasable — so these two recoveries log the exception's TYPE, as everywhere."""
    quoted = "Invalid 'input[0]': the text 'Karin Lindqvist, Nordlys Miljo AB' was refused."
    refusal = httpx.Response(400, json={"error": {"message": quoted, "type": "invalid_request_error"}})
    # a refusal of the replay itself, the one 400 that flips the loop to stored state (L1 REVISION 3), quoting it too
    replay_refusal = _param_error(quoted + " Items are not persisted when `store` is set to false.", "input", None)
    structured = json.dumps({"candidates": []})

    def search_handler(body: dict) -> httpx.Response:
        has_tools = bool(body.get("tools"))
        if has_tools and body.get("text", {}).get("format", {}).get("type") == "json_schema":
            return refusal
        return httpx.Response(200, json=_response(body["model"], "nothing found" if has_tools else structured))

    def replay_handler(body: dict) -> httpx.Response:
        if body["store"] is False and isinstance(body["input"], list):
            return replay_refusal
        resp = _response(body["model"], json.dumps({"mentions": []}))
        if isinstance(body["input"], str):
            resp["output"] = [_fn_call("c1", "https://v.example/org")]
        return httpx.Response(200, json=resp)

    async def fetch_page(args: dict) -> str:
        return "nothing"
    spec = ToolSpec("fetch_page", "Open a page", {"type": "object", "additionalProperties": False, "required": ["url"],
                                                  "properties": {"url": {"type": "string"}}}, fetch_page)
    with caplog.at_level(logging.WARNING, logger="phiuto.llm"):
        llm, _sent = _llm(search_handler, model_strong="gpt-5.4", model_fast="gpt-5-mini")
        asyncio.run(llm.search("seed.search", "sys", "user", CandidatesOut))
        llm, _sent = _llm(replay_handler, model_strong="gpt-5.6-terra")
        asyncio.run(llm.agent("people.explore", "sys", "user", PersonMentionsOut, tools=[spec], max_rounds=3))
    assert "Karin Lindqvist" not in caplog.text and "input[0]" not in caplog.text, caplog.text
    assert caplog.text.count("BadRequestError") == 2, "the type is still there: a fix needs to know what happened"
