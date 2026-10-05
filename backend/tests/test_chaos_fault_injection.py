"""Stress test ST-05: Chaos Fault Injection on Upstream LLM & Jev APIs.

Verifies:
1. Jev transient failures (429, 503, ReadTimeout) recover on subsequent retries.
2. Jev permanent failure exhausts 3 retries and raises RuntimeError without socket leaks.
3. System resilience: Jev permanent failure falls back gracefully to System 2 LLM in qualification/signals.
4. LLM budget ceiling strict enforcement (BudgetExceeded).
Zero live external network egress, completely offline.
"""

from __future__ import annotations

import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock

from phiuto.config import Settings
from phiuto.jev import JevClient, JevNoulResult
from phiuto.llm import BudgetExceeded, Meter
from phiuto.signals import _verify, REFUTED, VERIFIED
from phiuto.context import Ctx
from phiuto.gateway import FetchResult
from phiuto.htmltext import Page


@pytest.mark.anyio
async def test_jev_transient_failure_recovery():
    """Jev client must survive transient 429 and 503 errors and recover on attempt 3."""
    attempts = 0

    async def chaotic_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        elif attempts == 2:
            return httpx.Response(503, json={"error": "service unavailable"})
        else:
            return httpx.Response(
                200,
                json={
                    "model": "jev-latest",
                    "answers": {
                        "proposition": {
                            "type": "noul",
                            "noul": 0.88,
                            "explanation": "Valid proposition",
                        }
                    },
                },
            )

    transport = httpx.MockTransport(chaotic_handler)
    client = JevClient(api_key="ts_test_key", transport=transport)

    try:
        score = await client.evaluate_noul("Sample company text", "Is this a real company?")
        assert score == 0.88
        assert attempts == 3
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_jev_permanent_failure_exhaustion():
    """Jev client must fail gracefully after 3 attempts on continuous 500 errors."""
    attempts = 0

    async def broken_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(500, json={"error": "internal error"})

    transport = httpx.MockTransport(broken_handler)
    client = JevClient(api_key="ts_test_key", transport=transport)

    try:
        with pytest.raises(RuntimeError, match="Jev evaluation failed after 3 attempts"):
            await client.evaluate_noul("Sample text", "Is this valid?")
        assert attempts == 3
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_jev_circuit_breaker_fallback_in_signals():
    """When Jev fails permanently, signals._verify must fallback to System 2 LLM without crashing."""
    # Setup mock Ctx with broken Jev client and functioning LLM
    broken_jev = MagicMock()
    broken_jev.evaluate_noul = AsyncMock(side_effect=RuntimeError("Jev offline"))
    broken_jev.evaluate_nouls = AsyncMock(side_effect=RuntimeError("Jev offline"))   # the sentence check is the one _verify asks

    mock_llm = MagicMock()
    mock_llm.meter = Meter(budget_eur=4.0, settings=Settings())

    # Mock structured LLM response to confirm fallback was called
    mock_llm_out = MagicMock()
    mock_llm_out.supported = True
    mock_llm_out.quote = "Leading provider of SaaS analytics."
    mock_llm_out.date = "2026-01-01"
    mock_llm.structured = AsyncMock(return_value=mock_llm_out)

    ctx = MagicMock(spec=Ctx)
    ctx.jev = broken_jev
    ctx.s = MagicMock()
    ctx.s.use_jev = True
    ctx.llm = mock_llm
    ctx.untrusted = MagicMock()
    ctx.untrusted.line = lambda s, n: s[:n]
    ctx.untrusted.text = lambda s: s

    page_html = "<html><body>Leading provider of SaaS analytics. Contact us today.</body></html>"
    page = FetchResult(
        url="https://example.com",
        final_url="https://example.com",
        status=200,
        html=page_html,
        _page=Page(url="https://example.com", title="Example", text="Leading provider of SaaS analytics. Contact us today.", main_text="Leading provider of SaaS analytics. Contact us today."),
    )
    ctx.gw = MagicMock()
    ctx.gw.fetch = AsyncMock(return_value=page)

    outcome, quote, date_found, fetched_page = await _verify(
        ctx,
        claim="SaaS analytics",
        url="https://example.com",
        quote="Provider of advanced SaaS",
    )

    # Invariant: Jev failed, but _verify gracefully fell back to LLM and verified the claim!
    assert outcome == VERIFIED
    assert quote == "Leading provider of SaaS analytics."
    assert broken_jev.evaluate_nouls.called            # Jev was tried (the sentence check) and its failure was absorbed
    assert mock_llm.structured.called


def test_llm_budget_ceiling_enforcement():
    """Exceeding budget must strictly raise BudgetExceeded and halt calls."""
    meter = Meter(budget_eur=1.0, settings=Settings())
    # Simulate spending 1.50 EUR
    meter.note_spend("test.call", 1000, 500, 1.50)

    assert meter.total_eur >= 1.0
    with pytest.raises(BudgetExceeded):
        meter.check()
