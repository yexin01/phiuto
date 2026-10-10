"""The extras client's request caps follow the budgets of the extras that are ON (open item of the 2026-10-07 intake
review): apiclient's constants (600 in all, 400 to one host) sat below budgets the flags allow — ``dns`` at its default
600, GLEIF and the Archive up to 1,000 — and clipped them without a word."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from phiuto import apiclient, dnsfacts
from phiuto.apiclient import ApiBudgetSpent
from phiuto.extras import ExtrasFlags, make_extras_client

DOH = next(iter(dnsfacts.DNSFACTS_HOSTS))


def _client(flags: ExtrasFlags, sent: list[str]):
    api = make_extras_client(flags, user_agent="PhiutoTest/0",
                             transport=httpx.MockTransport(lambda r: sent.append(r.url.host) or httpx.Response(200, content=b"{}")))
    assert api is not None
    # the per-host spacing (dns.google 50 ms, the rest a second) is not what this test is about: 600 lookups would wait 30 s
    api._intervals = dict.fromkeys(api._intervals, 0.0)
    api._interval = 0.0
    return api


def _ask(api, url: str, n: int) -> None:
    async def go():
        try:
            for _ in range(n):
                await api.get_bytes(url)
        finally:
            await api.aclose()
    asyncio.run(go())


def test_dns_on_at_its_default_gets_every_lookup_its_budget_allows_and_not_one_more():
    flags = ExtrasFlags(dns=True)
    assert flags.dns_run_requests == 600 > apiclient.MAX_CALLS_PER_HOST
    sent: list[str] = []
    _ask(_client(flags, sent), f"https://{DOH}/resolve?name=example.com&type=MX", 600)
    assert sent.count(DOH) == 600
    sent = []
    with pytest.raises(ApiBudgetSpent):
        _ask(_client(flags, sent), f"https://{DOH}/resolve?name=example.com&type=MX", 601)
    assert sent.count(DOH) == 600


def test_with_the_defaults_off_the_caps_are_what_every_client_has():
    api = make_extras_client(ExtrasFlags(), user_agent="PhiutoTest/0")
    assert api is not None and (api._max_calls, api._max_per_host) == (apiclient.MAX_CALLS_PER_CLIENT,
                                                                       apiclient.MAX_CALLS_PER_HOST)
    asyncio.run(api.aclose())


def test_every_budget_the_environment_may_set_fits_and_a_budget_built_past_it_is_still_bounded():
    widest = ExtrasFlags.from_env({"PHIUTO_EXTRA_DNS": "1", "PHIUTO_EXTRA_DNS_RUN_REQUESTS": "99999",
                                   "PHIUTO_EXTRA_TIMELINE": "1", "PHIUTO_EXTRA_WAYBACK": "1", "PHIUTO_WAYBACK_RUN_CAP": "9999",
                                   "PHIUTO_GLEIF_MAX_REQUESTS": "9999", "PHIUTO_ATS_REQUESTS_PER_RUN": "9999",
                                   "PHIUTO_MARKETSIZE_MAX_CALLS": "9999"})
    budgets = (widest.dns_run_requests, widest.wayback_run_cap, widest.gleif_max_requests, widest.ats_requests_per_run,
               widest.marketsize_max_calls)
    api = make_extras_client(widest, user_agent="PhiutoTest/0")
    assert api is not None and (api._max_calls, api._max_per_host) == (sum(budgets), max(budgets))
    asyncio.run(api.aclose())
    hostile = make_extras_client(ExtrasFlags(dns=True, dns_run_requests=10**9), user_agent="PhiutoTest/0")
    assert hostile is not None and max(hostile._max_calls, hostile._max_per_host) <= 8_000
    asyncio.run(hostile.aclose())
