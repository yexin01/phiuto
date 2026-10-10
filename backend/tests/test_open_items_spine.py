"""Open items of the 2026-10-07 review round, each reproduced first and each pinned on the path production takes:

1. a 400 for an optional extra that a call running ALONGSIDE has already dropped is retried by every request built
   before the drop, and only by those (the real ``OpenAILLM`` over ``httpx.MockTransport``);
2. the fetch policy's shape check reads a host as the HTTP client will send it: a name IDNA2008 encodes and Python's
   IDNA2003 codec cannot is judged, not refused; a leading dot is malformed, not stripped; and the spellings only the
   host read folds (fullwidth letters and digits, the ideographic full stop) are judged as the resolver reads them;
3. a public server does not boot with the content check off, nor with an extra that sends every prospect's domain to
   a recipient SUBPROCESSORS does not list for the public scout (``load_hosting``);
4. the seller model and the playbook pass the personal-number mask at the store's door, as a run's do;
5. the operator's log says "withheld" for a fail-closed check, and hears once each time the pause file starts or stops
   refusing visitors.

Offline: no key, no network."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable

import httpx
import openai
import pytest

from phiuto.extras import ExtrasFlags
from phiuto.gateway import Gateway, GatewayRefused, check_url_shape
from phiuto.hosting import HostingConfigError, load_hosting
from phiuto.moderation import ModerationRun
from phiuto.schemas import CandidatesOut, QuoteCheckOut
from tests.conftest import SITE
from tests.test_hosting import GOOD
from tests.test_llm_hardening import SYS, USER, _body, _error, _llm, _wire
from tests.test_moderation import _client as _moderation_client
from tests.test_moderation import _ok as _moderation_ok
from tests.test_public_mode import ENV, NEIGHBOUR, VISITOR, held, public_config, public_runs


# ── 1. a 400 for an optional extra a call alongside has already dropped ─────────────────────────────────────────


def _together(n: int, call: Callable[[], Any]) -> list[Any]:
    async def main() -> list[Any]:
        return await asyncio.gather(*(call() for _ in range(n)), return_exceptions=True)
    return asyncio.run(main())


def _refusing(refused: Callable[[dict], bool], error: Callable[[], httpx.Response],
              answer: Callable[[dict], httpx.Response]) -> Callable[[httpx.Request], Any]:
    async def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        await asyncio.sleep(0.01)       # every call's first request is on the wire before the first refusal lands
        return error() if refused(body) else answer(body)
    return handler


def _no_cache_key() -> httpx.Response:
    return _error(400, "Unknown parameter: 'prompt_cache_key'.", code="unknown_parameter", param="prompt_cache_key")


def _no_reasoning() -> httpx.Response:
    return _error(400, "Unsupported parameter: 'reasoning.effort'.", code="unsupported_parameter",
                  param="reasoning.effort")


def _answer(body: dict) -> httpx.Response:
    return httpx.Response(200, json=_wire(body["model"]))


def _ask(llm: Any) -> Any:
    return llm.structured("signal.quote_check", SYS, USER, QuoteCheckOut, tier="fast")


def test_six_calls_in_flight_all_answer_when_the_account_refuses_the_prompt_cache_key():
    """The key is on by default: an account that refuses it failed five of six concurrent calls with the 400, because
    the five found it already dropped and read that as 'nothing left to drop'."""
    llm, sent = _llm(_refusing(lambda b: "prompt_cache_key" in b, _no_cache_key, _answer), budget=5.0,
                     model_fast="gpt-6-luna")
    out = _together(6, lambda: _ask(llm))
    assert [type(o).__name__ for o in out] == ["QuoteCheckOut"] * 6, out
    assert len(sent) == 12 and sum("prompt_cache_key" in b for b in sent) == 6, "one refusal and one retry per call"
    assert asyncio.run(llm.describe())["dropped_extras"] == ["prompt_cache_key"]


def test_a_request_built_without_the_dropped_extra_that_is_still_refused_for_it_ends_the_call():
    """The bound: the retry is for a request that CARRIED the extra. One that did not, refused for it all the same, would
    be sent again unchanged — so the call ends with the provider's 400, and the next call asks only once."""
    llm, sent = _llm(lambda r: _no_cache_key(), model_fast="gpt-6-luna")
    with pytest.raises(openai.BadRequestError):
        asyncio.run(_ask(llm))
    assert ["prompt_cache_key" in b for b in sent] == [True, False]
    with pytest.raises(openai.BadRequestError):
        asyncio.run(_ask(llm))
    assert len(sent) == 3 and "prompt_cache_key" not in sent[2]


def test_six_calls_in_flight_all_answer_when_the_model_refuses_reasoning():
    llm, sent = _llm(_refusing(lambda b: "reasoning" in b, _no_reasoning, _answer), budget=5.0,
                     model_fast="gpt-6-luna")
    out = _together(6, lambda: _ask(llm))
    assert [type(o).__name__ for o in out] == ["QuoteCheckOut"] * 6, out
    assert len(sent) == 12 and sum("reasoning" in b for b in sent) == 6


def test_a_request_sent_without_reasoning_that_is_refused_for_reasoning_ends_the_call():
    llm, sent = _llm(lambda r: _no_reasoning(), model_fast="gpt-6-luna")
    with pytest.raises(openai.BadRequestError):
        asyncio.run(_ask(llm))
    assert ["reasoning" in b for b in sent] == [True, False]


def test_six_searches_in_flight_all_answer_with_the_preview_tool_and_none_falls_back_to_two_steps():
    """The same race on the search tool's name: the calls that found it already renamed took the two-step fallback —
    two more paid requests each — instead of asking once more with the name the account knows."""
    def refused(body: dict) -> bool:
        return body["tools"][0]["type"] == "web_search"

    def wrong_tool() -> httpx.Response:
        return _error(400, "Invalid value: 'web_search'. Supported: 'web_search_preview'", code="invalid_value",
                      param="tools[0].type")

    def found(body: dict) -> httpx.Response:
        return httpx.Response(200, json=_wire(body["model"], json.dumps({"candidates": []}), searches=1))
    llm, sent = _llm(_refusing(refused, wrong_tool, found), budget=5.0, model_strong="gpt-5.6-terra")
    out = _together(6, lambda: llm.search("seed.search", "sys", "user", CandidatesOut))
    assert all(isinstance(o, tuple) for o in out), out
    assert len(sent) == 12 and sum(refused(b) for b in sent) == 6
    assert all((b.get("text") or {}).get("format") for b in sent), \
        "every request asked for the structured answer: none was the two-step fallback's prose"


# ── 2. the shape check reads a host as the HTTP client will send it ──────────────────────────────────────────────


def _checked(settings: Any, store: Any, url: str) -> str:
    """``Gateway._check_url`` — what every fetch and every redirect hop runs — with DNS skipped (the fixture web's
    flag): the refusal's words, or "" when the URL passes."""
    try:
        asyncio.run(Gateway(settings, store, trust_transport=True)._check_url(url))
    except GatewayRefused as exc:
        return str(exc)
    return ""


@pytest.mark.parametrize("host", ["موقع1.com", "שלום1.co.il"])
def test_a_name_idna2008_encodes_but_the_idna2003_codec_cannot_is_not_refused(settings, store, host):
    """A right-to-left label ending in a digit: Python's codec refuses it (BIDI rule 3 of IDNA2003), httpx sends it
    (IDNA2008: ``xn--1-znc0alp.com``). It passed before the host read and must pass again."""
    check_url_shape(f"https://{host}/")
    assert _checked(settings, store, f"https://{host}/om-oss") == ""


@pytest.mark.parametrize("url, why", [("https://موقع1.internal/", "internal hostname"),
                                      ("https://موقع1.local/", "internal hostname"),
                                      ("https://موقع1.linkedin.com/in/x", "deny-listed host: linkedin.com")])
def test_such_a_name_is_judged_as_it_is_sent_not_waved_through(settings, store, url, why):
    with pytest.raises(GatewayRefused, match=why):
        check_url_shape(url)
    assert why in _checked(settings, store, url)


def test_a_name_neither_codec_can_encode_is_still_refused():
    with pytest.raises(GatewayRefused, match="not a valid address"):
        check_url_shape("https://" + "ä" * 70 + ".example/")          # a label too long for punycode, either way


@pytest.mark.parametrize("url", ["http://.internal/", "http://..internal/", "http://.local/", "http://.localhost/",
                                 "http://.metadata.google.internal/", "http://。internal/", "http://．local/",
                                 "http://.example.com/"])
def test_a_leading_dot_is_malformed_not_stripped(settings, store, url):
    """Only a TRAILING dot is the root label. ".internal" read as "internal" is a single-label name a resolver completes
    with its search domains; before the host read every one of these was refused, and they must be again."""
    with pytest.raises(GatewayRefused, match="not a valid address"):
        check_url_shape(url)
    assert _checked(settings, store, url) == "not a valid address"


def test_a_trailing_dot_and_an_empty_host_read_as_before():
    check_url_shape("https://acme.se./")
    for url, why in (("http://foo.internal./", "internal hostname"), ("http://./", "no host"), ("http://../", "no host")):
        with pytest.raises(GatewayRefused, match=why):
            check_url_shape(url)


# The spellings the gateway's host read folds and nothing after it does: NFKC maps fullwidth letters and digits, and
# the ideographic full stop is a dot to the IDNA codec the resolver uses. The REASON is asserted — a refusal for being
# unreadable would vanish the day a codec reads the name; one for being internal holds.
FOLDED = [("http://ｌｏｃａｌｈｏｓｔ/", "internal hostname"), ("http://１２７.０.０.１/", "IP-literal host"),
          ("http://foo.ｉｎｔｅｒｎａｌ/", "internal hostname"), ("https://www.ｌｉｎｋｅｄｉｎ.com/in/x", "deny-listed host: linkedin.com"),
          ("http://localhost。/", "internal hostname"), ("http://127。0。0。1/", "IP-literal host"),
          ("http://foo。internal/", "internal hostname"), ("http://db｡internal/", "internal hostname")]


@pytest.mark.parametrize("url, why", FOLDED)
def test_a_folded_spelling_is_refused_for_what_it_names(settings, store, url, why):
    with pytest.raises(GatewayRefused, match=why):
        check_url_shape(url)
    assert why in _checked(settings, store, url)


# ── 3. what a public server will not boot with ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("change, complaint", [
    ({"PHIUTO_MODERATION": "0"}, "PHIUTO_MODERATION must NOT be set to off in public mode"),
    ({"PHIUTO_MODERATION": "off"}, "PHIUTO_MODERATION must NOT be set to off in public mode"),
    ({"PHIUTO_MODERATION": " False "}, "PHIUTO_MODERATION must NOT be set to off in public mode"),
    ({"PHIUTO_EXTRA_DNS": "1"}, "PHIUTO_EXTRA_DNS must NOT be set in public mode"),
    ({"PHIUTO_EXTRA_DNS": "yes"}, "PHIUTO_EXTRA_DNS must NOT be set in public mode"),
    ({"PHIUTO_EXTRA_WAYBACK": "On"}, "PHIUTO_EXTRA_WAYBACK must NOT be set in public mode"),
])
def test_public_mode_refuses_the_content_check_off_and_an_unlisted_recipient_on(change, complaint):
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**ENV, **change})
    message = str(refused.value)
    assert message.startswith("Public mode cannot start:") and complaint in message, message
    assert message.count("\n  - ") == 1, "nothing else about the environment is wrong"
    (name, value), = change.items()
    assert f"{name}={value}" not in message and repr(value) not in message, "a value is never echoed"


def test_the_boot_check_reads_each_switch_exactly_as_a_run_does():
    """``config.get_settings`` builds the run's flags with ``ExtrasFlags.from_env``: a word that reads as on, or as
    nothing, keeps the content check on, and the boot must not disagree with the run in either direction."""
    for word in ("0", "off", "no", "false", "OFF", "", "1", "on", "maybe", "  "):
        env = {**ENV, "PHIUTO_MODERATION": word, "PHIUTO_EXTRA_DNS": word}
        flags = ExtrasFlags.from_env(env)
        try:
            load_hosting(env)
            booted = True
        except HostingConfigError:
            booted = False
        assert booted == (flags.moderation and not flags.dns), word


@pytest.mark.parametrize("change", [
    {}, {"PHIUTO_MODERATION": "1"}, {"PHIUTO_EXTRA_DNS": "0"}, {"PHIUTO_EXTRA_WAYBACK": "off"},
    {"PHIUTO_EXTRA_TIMELINE": "1"},                     # the prospect's own robots.txt and sitemaps, via the gateway
    {"PHIUTO_EXTRA_ATS": "1", "PHIUTO_EXTRA_GLEIF": "1", "PHIUTO_EXTRA_MARKETSIZE": "1", "PHIUTO_EXTRA_SITEFACTS": "1",
     "PHIUTO_EXTRA_NEWSROOM": "1", "PHIUTO_EXTRA_REGISTER_FR": "1", "PHIUTO_EXTRAS": "0"},
    {"PHIUTO_MODERATION_MAX_REQUESTS": "0"},            # a spent cap fails CLOSED: everything withheld, nothing shown
])
def test_what_a_public_server_still_boots_with(change):
    assert load_hosting({**ENV, **change}).public


def test_hosted_and_local_mode_are_unchanged():
    switches = {"PHIUTO_MODERATION": "0", "PHIUTO_EXTRA_DNS": "1", "PHIUTO_EXTRA_WAYBACK": "1"}
    assert load_hosting({**GOOD, **switches}).hosted
    assert load_hosting(switches).mode == "local"


# ── 4. the seller model and the playbook pass the personal-number mask at the store's door ───────────────────────


def _model() -> dict[str, Any]:
    return {"seller_name": "Nordlys AB, org.nr 556123-4567",
            "offer": {"value": "Redovisning för enskild firma (Org.nr 811218-9876)", "evidence": [
                {"quote": "Org.nr 811218-9876", "url": "https://nordlys.example/om"}]},
            "competitors": [{"name": "Kalkyl AB", "angle": "556123-4567 is a company"}]}


def _stored(store: Any, table: str) -> str:
    rows = store._all(f"SELECT json FROM {table}")
    assert len(rows) == 1
    return str(rows[0]["json"])


def test_a_seller_model_is_stored_with_a_personnummer_masked_and_an_org_nr_kept(store):
    model = _model()
    store.save_seller_model("nordlys", model, document_ids=["d1"])
    raw = _stored(store, "seller_models")
    assert "811218-9876" not in raw and raw.count("[personnummer]") == 2
    assert raw.count("556123-4567") == 2, "a company's organisation number is not a person's"
    assert store.latest_seller_model("nordlys")["offer"]["evidence"][0]["quote"] == "Org.nr [personnummer]"
    assert model == _model(), "the caller's object is not changed"


@pytest.mark.parametrize("document_ids", [None, ["d1"]])        # the approve route reads them from the draft
def test_a_playbook_version_is_stored_with_a_personnummer_masked_and_an_org_nr_kept(store, document_ids):
    playbook = {"summary": "Start with sole traders such as 811218-9876", "segments": [
        {"name": "Byggfirmor", "rationale": "Like Nordlys AB (556123-4567), quoted: 'Org.nr 811218-9876'"}]}
    store.save_strategy("nordlys", playbook, document_ids=document_ids)
    raw = _stored(store, "strategies")
    assert "811218-9876" not in raw and raw.count("[personnummer]") == 2 and "556123-4567" in raw
    assert store.latest_strategy("nordlys")["summary"] == "Start with sole traders such as [personnummer]"


# ── 5. the operator's log ────────────────────────────────────────────────────────────────────────────────────────


def _incomplete_lines(caplog: Any) -> list[str]:
    return [r.getMessage() for r in caplog.records
            if r.name == "phiuto.moderation" and "moderation check incomplete" in r.getMessage()]


def test_a_fail_closed_check_that_could_not_answer_logs_the_texts_as_withheld(caplog):
    caplog.set_level(logging.WARNING, logger="phiuto.moderation")
    client, _ = _moderation_client(lambda body: httpx.Response(500, json={}))
    strings = {"a": "Förpackningsmaskiner", "b": "Säljer till bryggerier"}
    closed = ModerationRun(client, max_retries=0, fail_closed=True)
    assert asyncio.run(closed.screen(strings)) == {"a": "", "b": ""}           # withheld, as the line now says
    assert _incomplete_lines(caplog) == ["moderation check incomplete (error, InternalServerError): 2 of 2 texts "
                                         "withheld"]
    caplog.clear()
    opened = ModerationRun(client, max_retries=0)
    assert asyncio.run(opened.screen(strings)) == strings                      # shown, as it always said
    assert _incomplete_lines(caplog)[0].endswith("2 of 2 texts shown unmoderated")


def test_a_fail_closed_check_that_answers_logs_nothing_incomplete(caplog):
    caplog.set_level(logging.WARNING, logger="phiuto.moderation")
    client, _ = _moderation_client(_moderation_ok)
    asyncio.run(ModerationRun(client, max_retries=0, fail_closed=True).screen({"a": "Förpackningsmaskiner"}))
    assert _incomplete_lines(caplog) == []


def test_the_pause_file_is_logged_once_when_it_starts_refusing_and_once_when_it_stops(settings, caplog):
    caplog.set_level(logging.WARNING, logger="phiuto.tenancy")

    def said() -> list[str]:
        return [r.getMessage() for r in caplog.records if r.name == "phiuto.tenancy" and "pause file" in r.getMessage()]

    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        assert runs.admission_state() == (True, "ok") and said() == []
        pause = settings.data_dir / "PAUSED"
        pause.write_text("abuse run, 2026-10-07")
        for _ in range(3):
            assert runs.admission_state() == (False, "closing")
        assert said() == ["the pause file PAUSED now refuses every new scout"]
        pause.unlink()
        for _ in range(3):
            assert runs.admission_state() == (True, "ok")
        runs.start_public(SITE, client_ip=VISITOR)
        runs.start_public(SITE, client_ip=NEIGHBOUR)
        assert said() == ["the pause file PAUSED now refuses every new scout",
                          "the pause file PAUSED is gone: new scouts are admitted again"]
        await runs.shutdown()
        control.close()

    asyncio.run(body())
