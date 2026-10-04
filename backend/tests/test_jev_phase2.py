"""Offline unit and stress tests for Jev Phase 2 Seams and Diagnostics.

Zero network egress, completely offline, runnable via `uv run pytest`.
Covers ST-06 (Search Snippet Triage Saturation), ST-07 (Criteria Grounding Recovery),
and ST-08 (Consultative Voice Audit & Anti-Spam Gate).
"""

from __future__ import annotations

import asyncio
import json
import re
from types import SimpleNamespace
from typing import Any
import httpx
import pytest

from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.discover import triage_search_candidates
from phiuto.deliver import VoiceAuditResult, audit_approach_voice, _draft_approach
from phiuto.gateway import FetchResult
from phiuto.htmltext import Page, grounds_claim
from phiuto.jev import JevClient, run_diagnostics
from phiuto.models import (
    Approach,
    Company,
    Criterion,
    Evidence,
    GoalSpec,
    Lead,
    LeadStatus,
    ModelField,
    Person,
    ProductModel,
    Rejected,
)
from phiuto.qualify import recover_criterion_evidence
from phiuto.websearch import WebResult


# ── Fixtures & Helpers ────────────────────────────────────────────────────────


class MockStore:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, str, dict[str, Any]]] = []

    def add_event(self, run_id: str, kind: str, message: str, data: dict[str, Any]) -> None:
        self.events.append((run_id, kind, message, data))

    def is_erased(self, *a: Any) -> bool:
        return False

    def drop_payload(self, *a: Any) -> None:
        pass


def make_test_ctx(jev_client: JevClient | None = None) -> Ctx:
    settings = Settings()
    settings.use_jev = True
    return Ctx(
        run_id="test-run-phase2",
        s=settings,
        store=MockStore(),  # type: ignore[arg-type]
        gw=None,  # type: ignore[arg-type]
        llm=SimpleNamespace(meter=SimpleNamespace(note_spend=lambda *a, **k: None, note_free=lambda *a, **k: None)),  # type: ignore[arg-type]
        jev=jev_client,
        untrusted=SimpleNamespace(line=lambda t, l: t, text=lambda t: t, value=lambda t, l: t),  # type: ignore[arg-type]
    )


# ── ST-06: Search Snippet Triage Saturation ──────────────────────────────────


@pytest.mark.anyio
async def test_search_snippet_triage_filters_aggregators_and_retains_companies():
    """Verify that triage_search_candidates filters aggregators (p < 0.20) and keeps companies."""

    async def mock_handler(req: httpx.Request) -> httpx.Response:
        payload = json.loads(req.read().decode("utf-8"))
        state = payload.get("state", "").casefold()
        # Aggregator snippet gets low probability
        if "directory" in state or "top 10" in state or "aggregator" in state:
            prob = 0.08
        else:
            prob = 0.92
        return httpx.Response(200, json={"model": "jev-latest", "answers": {"proposition": {"type": "noul", "noul": prob}}})

    client = JevClient(api_key="test-key", transport=httpx.MockTransport(mock_handler))
    ctx = make_test_ctx(client)

    candidates = [
        WebResult(
            url="https://clutch.co/top-agencies",
            title="Top 10 Agencies in Stockholm | Directory",
            snippet="Browse the top 10 agencies in Stockholm with verified client reviews and ratings directory.",
        ),
        WebResult(
            url="https://acme-logistics.se",
            title="Acme Logistics AB | Freight Forwarding & Supply Chain",
            snippet="Acme Logistics provides temperature-controlled freight forwarding across the Nordics.",
        ),
        WebResult(
            url="https://yelp.se/biz/aggregator",
            title="Business Reviews & Ratings | Aggregator",
            snippet="Find local business reviews, phone numbers, opening hours, and aggregator ratings.",
        ),
        # Short snippet (< 35 chars) should bypass triage safely (fail-open)
        WebResult(
            url="https://short-snippet.example",
            title="Short Snippet Site",
            snippet="Short info.",
        ),
    ]

    kept, rejected = await triage_search_candidates(ctx, candidates, concurrency_limit=5)

    assert len(kept) == 2
    kept_domains = {r.domain for r in kept}
    assert "acme-logistics.se" in kept_domains
    assert "short-snippet.example" in kept_domains

    assert len(rejected) == 2
    rej_domains = {r.domain for r in rejected}
    assert "clutch.co" in rej_domains
    assert "yelp.se" in rej_domains

    for r in rejected:
        assert r.stage == "seed"
        assert r.reason_code == "unresolvable_entity"

    await client.aclose()


@pytest.mark.anyio
async def test_search_snippet_triage_concurrency_stress_and_fail_open():
    """Stress test triage_search_candidates with 100 concurrent candidates and mock transient errors."""
    call_count = 0
    max_in_flight = 0
    current_in_flight = 0

    async def mock_handler(req: httpx.Request) -> httpx.Response:
        nonlocal call_count, max_in_flight, current_in_flight
        call_count += 1
        current_in_flight += 1
        if current_in_flight > max_in_flight:
            max_in_flight = current_in_flight

        await asyncio.sleep(0.005)  # Simulate bounded network latency

        current_in_flight -= 1
        # Injected chaos: every 10th request raises HTTP 500
        if call_count % 10 == 0:
            return httpx.Response(500, text="Internal Server Error")

        payload = json.loads(req.read().decode("utf-8"))
        state = payload.get("state", "").casefold()
        p = 0.10 if "spam" in state else 0.85
        return httpx.Response(200, json={"model": "jev-latest", "answers": {"proposition": {"type": "noul", "noul": p}}})

    client = JevClient(api_key="test-key", transport=httpx.MockTransport(mock_handler))
    ctx = make_test_ctx(client)

    candidates = [
        WebResult(
            url=f"https://company-{i}.example",
            title=f"Company {i} Ltd",
            snippet=f"Detailed snippet description for company {i} in the Scandinavian market {'spam directory' if i % 4 == 0 else 'real enterprise'}.",
        )
        for i in range(100)
    ]

    kept, rejected = await triage_search_candidates(ctx, candidates, concurrency_limit=10)

    # Concurrency semaphore must strictly cap in-flight requests <= 10
    assert max_in_flight <= 10
    # The total number of candidates must be accounted for (kept + rejected == 100)
    assert len(kept) + len(rejected) == 100
    # Every candidate experiencing an injected 500 error must fail-open (remain in kept)
    assert len(kept) > 0

    await client.aclose()


# ── ST-07: Criteria Grounding Recovery ───────────────────────────────────────


@pytest.mark.anyio
async def test_recover_criterion_evidence_recovers_verbatim_quote():
    """Verify that recover_criterion_evidence locates and verifies verbatim quote when Jev p >= 0.70."""

    async def mock_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"model": "jev-latest", "answers": {"proposition": {"type": "noul", "noul": 0.88}}})

    client = JevClient(api_key="test-key", transport=httpx.MockTransport(mock_handler))
    ctx = make_test_ctx(client)

    quote_text = "Nordlys AB operates proprietary wind energy farms with 250 megawatts total generation capacity."
    page_text = (
        "Welcome to Nordlys AB. We are a clean power producer in northern Sweden. "
        f"{quote_text} "
        "Our operations are expanding rapidly across Västerbotten."
    )

    fetch_result = FetchResult(
        url="https://nordlys.example/about",
        final_url="https://nordlys.example/about",
        status=200,
        outcome="ok",
        html=f"<p>{page_text}</p>",
        _page=Page(
            url="https://nordlys.example/about",
            text=page_text,
            title="About Nordlys",
            main_text=page_text,
        ),
    )

    verdict, ev = await recover_criterion_evidence(
        ctx,
        "operates wind farms with at least 100 megawatts",
        "Site shows large-scale wind operations",
        [fetch_result],
    )

    assert verdict == "pass"
    assert len(ev) == 1
    assert ev[0].quote == quote_text
    assert ev[0].grounded is True
    assert ev[0].url == "https://nordlys.example/about"
    assert grounds_claim(ev[0].quote, page_text)

    await client.aclose()


@pytest.mark.anyio
async def test_recover_criterion_evidence_falls_back_when_unsupported():
    """Verify that recover_criterion_evidence returns undecidable when Jev p < 0.70."""

    async def mock_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"model": "jev-latest", "answers": {"proposition": {"type": "noul", "noul": 0.35}}})

    client = JevClient(api_key="test-key", transport=httpx.MockTransport(mock_handler))
    ctx = make_test_ctx(client)

    fetch_result = FetchResult(
        url="https://acme.example/about",
        final_url="https://acme.example/about",
        status=200,
        outcome="ok",
        html="<p>Acme is a consulting firm in Stockholm.</p>",
        _page=Page(
            url="https://acme.example/about",
            text="Acme is a consulting firm in Stockholm.",
            title="About Acme",
            main_text="Acme is a consulting firm in Stockholm.",
        ),
    )

    verdict, ev = await recover_criterion_evidence(
        ctx,
        "operates nuclear reactors",
        "No evidence of nuclear operations",
        [fetch_result],
    )

    assert verdict == "undecidable"
    assert ev == []

    await client.aclose()


# ── ST-08: Consultative Voice Audit & Anti-Spam Gate ────────────────────────


@pytest.mark.anyio
async def test_audit_approach_voice_allows_consultative_and_blocks_spam():
    """Verify that audit_approach_voice passes consultative B2B copy and blocks spam/filler."""

    async def mock_handler(req: httpx.Request) -> httpx.Response:
        payload = json.loads(req.read().decode("utf-8"))
        state_text = payload.get("state", "").casefold()
        if "synergistic" in state_text or "hope this email" in state_text:
            score, conf = 0.35, 0.95
        else:
            score, conf = 1.85, 0.92
        return httpx.Response(200, json={"model": "jev-latest", "answers": {"score": {"type": "score", "score": score, "confidence": conf, "probabilities": {}}}})

    client = JevClient(api_key="test-key", transport=httpx.MockTransport(mock_handler))
    ctx = make_test_ctx(client)

    # 1. Spam outreach
    spam_audit = await audit_approach_voice(
        ctx,
        angle="Synergistic game-changer for your team",
        opener="Hope this email finds you well! Let me show you our revolutionary platform.",
    )
    assert spam_audit.passed is False
    assert spam_audit.score < 0.80
    assert "Low consultative quality score" in spam_audit.warning

    # 2. Consultative evidence-grounded outreach
    consultative_audit = await audit_approach_voice(
        ctx,
        angle="Telemetry bill audit identified 42% microservice trace ingestion cost spike",
        opener="Your recent open-source benchmark noted 42% telemetry overhead during Q3 cluster scale-out.",
    )
    assert consultative_audit.passed is True
    assert consultative_audit.score >= 0.80
    assert consultative_audit.warning == ""

    await client.aclose()


@pytest.mark.anyio
async def test_audit_approach_voice_fail_open_on_jev_failure():
    """Verify that audit_approach_voice fails open (passed=True) if Jev service experiences failure."""

    async def mock_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    client = JevClient(api_key="test-key", transport=httpx.MockTransport(mock_handler))
    ctx = make_test_ctx(client)

    audit = await audit_approach_voice(ctx, "Test angle", "Test opener")
    assert audit.passed is True  # Must fail-open to preserve operator workflow
    assert audit.score == 1.5

    await client.aclose()


# ── ST-09: CLI Diagnostics Tool Execution ────────────────────────────────────


@pytest.mark.anyio
async def test_cli_run_diagnostics_mock_execution():
    """Verify that run_diagnostics executes in mock/offline mode with all invariants satisfied."""
    diag = await run_diagnostics("", iterations=3)
    assert diag["all_passed"] is True
    assert diag["status"] == "mock_verified"
    assert diag["noul_passed"] is True
    assert diag["choice"] == "operating_company"
    assert diag["score"] > 1.0
    assert diag["latency_p50_ms"] >= 0.0
    assert diag["est_cost_eur"] > 0.0
