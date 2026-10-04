"""``phiuto.apiclient.ApiClient`` — the fixed-host JSON client every open-data source and the booking verification share
(booking security review 2026-10-01, L1-04 and L3-05): an answer is cut off as it inflates, not after; a refusal is
never read; no redirect is followed; and httpx's own INFO line, which prints the full URL, is not logged."""

from __future__ import annotations

import asyncio
import gzip
import logging

import httpx
import pytest

from phiuto import apiclient
from phiuto.apiclient import ApiClient, ApiUnavailable

HOST = "api.example.test"
URL = f"https://{HOST}/v1/thing"


def client(handler, **kwargs) -> ApiClient:
    return ApiClient({HOST}, user_agent="phiuto-test", min_interval_s=0.0, transport=httpx.MockTransport(handler), **kwargs)


def run(coro):
    return asyncio.run(coro)


def test_an_answer_is_cut_off_while_it_inflates_not_after(monkeypatch):
    """A 194 KB gzip that inflates to 200 MB answered "larger than" only AFTER the allocation; the cap now stops the read
    at the first chunk past it."""
    monkeypatch.setattr(apiclient, "_MAX_BYTES", 50_000)
    bomb = gzip.compress(b"[" + b"0," * 5_000_000 + b"0]")
    assert len(bomb) < 50_000 * 10
    read = {"bytes": 0}

    class Tracked(httpx.AsyncByteStream):
        async def __aiter__(self):
            for start in range(0, len(bomb), 1024):
                piece = bomb[start:start + 1024]
                read["bytes"] += len(piece)
                yield piece

    def handler(request):
        return httpx.Response(200, headers={"content-encoding": "gzip"}, stream=Tracked())

    with pytest.raises(ApiUnavailable, match="larger than 50000 bytes"):
        run(client(handler).get_json(URL))
    assert read["bytes"] < len(bomb), "the whole compressed body was read before the cap looked at it"


def test_an_answer_that_is_not_a_200_is_not_read_and_says_its_status():
    read = {"bytes": 0}

    class Tracked(httpx.AsyncByteStream):
        async def __aiter__(self):
            read["bytes"] += 1
            yield b"x" * 10

    for status in (302, 403, 404, 429, 500, 503):
        with pytest.raises(ApiUnavailable) as caught:
            run(client(lambda request, status=status: httpx.Response(status, headers={"location": "https://evil.example/"},
                                                                   stream=Tracked())).get_json(URL))
        assert caught.value.status == status and "evil.example" not in str(caught.value)
    assert read["bytes"] == 0


def test_json_is_parsed_and_a_body_that_is_not_json_is_unavailable():
    assert run(client(lambda request: httpx.Response(200, json={"ok": [1, 2]})).get_json(URL)) == {"ok": [1, 2]}
    for body in (b"<html>", b"", b"\xff\xfe"):
        with pytest.raises(ApiUnavailable, match="not JSON"):
            run(client(lambda request, body=body: httpx.Response(200, content=body)).get_json(URL))


def test_a_host_off_the_allow_list_is_refused_before_anything_is_sent():
    sent = []
    with pytest.raises(ApiUnavailable, match="allow-list"):
        run(client(lambda request: sent.append(request) or httpx.Response(200, json={})).get_json("https://evil.example/x"))
    assert sent == []


def test_a_transport_failure_is_the_hosts_name_and_the_exceptions_type_only():
    def handler(request):
        raise httpx.ConnectError("secret-token-in-the-message")

    with pytest.raises(ApiUnavailable) as caught:
        run(client(handler).get_json(URL, headers={"Authorization": "Bearer secret-token-in-the-message"}))  # guard:allow-secret
    assert str(caught.value) == f"{HOST}: ConnectError"


def test_httpx_logs_no_request_line_at_info(caplog):
    """httpx's "HTTP Request: GET <full URL>" is INFO: a path that holds an identifier must not be written by an operator
    who raises the root logger."""
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
    with caplog.at_level(logging.INFO):
        logging.getLogger("httpx").info("HTTP Request: GET https://api.example.test/scheduled_events/ABC/invitees/DEF")
    assert "invitees/DEF" not in caplog.text


def test_the_client_ignores_the_environments_proxy_and_follows_no_redirect(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    c = ApiClient({HOST}, user_agent="phiuto-test", min_interval_s=0.0)
    assert c._client.follow_redirects is False and c._client._trust_env is False
    run(c.aclose())
