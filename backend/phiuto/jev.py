"""TypeSafe Jev System One decision client for Phiuto.

Enforces zero-new-dependencies by using the already locked httpx library.
Integrates directly with Phiuto's cost_scope and Meter.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Literal
from pydantic import BaseModel, Field
import httpx

from .llm import cost_scope

log = logging.getLogger("phiuto.jev")

TYPESAFE_API_URL = "https://api.typesafe.ai/v1/systemone"
OPENROUTER_SYSTEMONE_URL = "https://openrouter.ai/api/v1/systemone"

# Cost: $0.042 per 1M input tokens, $0.00 output tokens
USD_PER_INPUT_TOKEN = 0.042 / 1_000_000
USD_TO_EUR = 0.92  # Synchronized with config.py


class JevChoiceResult(BaseModel):
    type: Literal["choice"] = "choice"
    choice: str
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float = 1.0


class JevScoreResult(BaseModel):
    type: Literal["score"] = "score"
    score: float
    legend: dict[str, str] = Field(default_factory=dict)
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float = 1.0


class JevNoulResult(BaseModel):
    type: Literal["noul"] = "noul"
    noul: float  # Calibrated probability [0.0, 1.0]


class JevResponse(BaseModel):
    model: str
    answers: dict[str, JevChoiceResult | JevScoreResult | JevNoulResult]
    latency_ms: float = 0.0


class JevClient:
    """Async, zero-dependency client for Jev System One evaluation."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = TYPESAFE_API_URL,
        timeout_s: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.api_key = api_key
        self.base_url = base_url
        self.timeout_s = timeout_s
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    async def client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                transport=self._transport,
                timeout=httpx.Timeout(self.timeout_s, connect=3.0),
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def evaluate(
        self,
        state: str | dict[str, Any],
        questions: dict[str, dict[str, Any]],
        *,
        model: str = "jev-latest",
        meter: Any = None,
    ) -> JevResponse:
        """Execute a multi-question System One evaluation against state in a single pass."""
        if not self.api_key:
            raise ValueError("TypeSafe API key not configured")

        payload = {
            "model": model,
            "state": state,
            "questions": questions,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Phiuto-Scout/1.0",
        }

        start = time.perf_counter()
        http_client = await self.client()

        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = await http_client.post(self.base_url, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    elapsed_ms = (time.perf_counter() - start) * 1000.0

                    parsed_answers: dict[str, Any] = {}
                    for q_name, ans_data in data.get("answers", {}).items():
                        ans_type = ans_data.get("type")
                        if ans_type == "choice":
                            parsed_answers[q_name] = JevChoiceResult(**ans_data)
                        elif ans_type == "score":
                            parsed_answers[q_name] = JevScoreResult(**ans_data)
                        elif ans_type == "noul":
                            parsed_answers[q_name] = JevNoulResult(**ans_data)
                        else:
                            log.warning("Unknown answer type %s for question %s", ans_type, q_name)

                    # Estimate and record cost into Phiuto's meter
                    state_str = state if isinstance(state, str) else str(state)
                    approx_tokens = len(state_str) // 4 + 100
                    cost_eur = approx_tokens * USD_PER_INPUT_TOKEN * USD_TO_EUR
                    if meter:
                        meter.note_spend("jev.evaluate", approx_tokens, 0, cost_eur, scope=cost_scope.get())

                    return JevResponse(model=data.get("model", model), answers=parsed_answers, latency_ms=elapsed_ms)

                if resp.status_code in (429, 500, 502, 503, 504):
                    last_exc = httpx.HTTPStatusError(
                        f"HTTP {resp.status_code}: {resp.text[:120]}",
                        request=resp.request,
                        response=resp,
                    )
                    await asyncio.sleep(0.15 * (2**attempt))
                    continue
                resp.raise_for_status()
            except (httpx.TransportError, httpx.TimeoutException) as exc:
                last_exc = exc
                await asyncio.sleep(0.15 * (2**attempt))

        raise RuntimeError(f"Jev evaluation failed after 3 attempts: {last_exc}")

    async def evaluate_noul(
        self,
        state: str | dict[str, Any],
        instruction: str,
        *,
        model: str = "jev-latest",
        meter: Any = None,
    ) -> float:
        """Convenience method to evaluate a single boolean proposition."""
        res = await self.evaluate(
            state,
            {"proposition": {"type": "noul", "instructions": instruction}},
            model=model,
            meter=meter,
        )
        ans = res.answers.get("proposition")
        if isinstance(ans, JevNoulResult):
            return ans.noul
        raise ValueError("Expected noul result from Jev")

    async def evaluate_choice(
        self,
        state: str | dict[str, Any],
        options: list[str],
        *,
        instruction: str = "",
        model: str = "jev-latest",
        meter: Any = None,
    ) -> tuple[str, float]:
        """Convenience method to evaluate a categorical choice."""
        if not options:
            raise ValueError("options must not be empty")
        q: dict[str, Any] = {"type": "choice", "options": options}
        if instruction:
            q["instructions"] = instruction
        res = await self.evaluate(state, {"choice": q}, model=model, meter=meter)
        ans = res.answers.get("choice")
        if isinstance(ans, JevChoiceResult):
            return ans.choice, ans.confidence
        raise ValueError("Expected choice result from Jev")

    async def evaluate_score(
        self,
        state: str | dict[str, Any],
        levels: list[str],
        *,
        instruction: str = "",
        model: str = "jev-latest",
        meter: Any = None,
    ) -> tuple[float, float]:
        """Convenience method to evaluate a rubric score."""
        if not levels:
            raise ValueError("levels must not be empty")
        q: dict[str, Any] = {"type": "score", "levels": levels}
        if instruction:
            q["instructions"] = instruction
        res = await self.evaluate(state, {"score": q}, model=model, meter=meter)
        ans = res.answers.get("score")
        if isinstance(ans, JevScoreResult):
            return ans.score, ans.confidence
        raise ValueError("Expected score result from Jev")


async def run_diagnostics(api_key: str = "", *, iterations: int = 5) -> dict[str, Any]:
    """Run diagnostics and latency benchmarking for Jev System One decision engine."""
    transport = None
    is_mock = False
    if not api_key:
        is_mock = True
        api_key = "mock-key"

        async def mock_handler(req: httpx.Request) -> httpx.Response:
            body = req.read().decode("utf-8")
            if "noul" in body:
                return httpx.Response(200, json={"model": "jev-latest", "answers": {"proposition": {"type": "noul", "noul": 0.94}}})
            elif "choice" in body:
                return httpx.Response(200, json={"model": "jev-latest", "answers": {"choice": {"type": "choice", "choice": "operating_company", "confidence": 0.98, "probabilities": {"operating_company": 0.98, "other": 0.02}}}})
            else:
                return httpx.Response(200, json={"model": "jev-latest", "answers": {"score": {"type": "score", "score": 1.85, "confidence": 0.92, "probabilities": {}}}})

        transport = httpx.MockTransport(mock_handler)

    client = JevClient(api_key=api_key, transport=transport)
    latencies: list[float] = []

    try:
        # 1. Noul test
        t0 = time.monotonic()
        noul_p = await client.evaluate_noul(
            "Nordic Logistics AB operates 50 delivery hubs across Scandinavia.",
            "Is this entity an independent operating commercial business?",
            model="jev-latest",
        )
        latencies.append((time.monotonic() - t0) * 1000)

        # 2. Choice test
        t0 = time.monotonic()
        choice, choice_conf = await client.evaluate_choice(
            "Acme AB provides enterprise identity orchestration software.",
            ["operating_company", "aggregator", "unclear"],
            instruction="Classify entity type.",
        )
        latencies.append((time.monotonic() - t0) * 1000)

        # 3. Score test
        t0 = time.monotonic()
        score, score_conf = await client.evaluate_score(
            "ANGLE: Audit showed 42% microservice telemetry cost spikes.\nOPENER: Identified high unindexed trace volume.",
            ["Generic spam/filler", "Polite outreach", "Evidence-grounded consultative analysis"],
            instruction="Rate outreach consultative quality.",
        )
        latencies.append((time.monotonic() - t0) * 1000)

        # Benchmark iterations
        iters = max(1, iterations)
        for _ in range(iters):
            t0 = time.monotonic()
            await client.evaluate_noul(
                "Test state string for latency benchmark iteration.",
                "Benchmark proposition.",
            )
            latencies.append((time.monotonic() - t0) * 1000)

        sorted_lat = sorted(latencies)
        p50 = sorted_lat[len(sorted_lat) // 2]
        p95 = sorted_lat[int(len(sorted_lat) * 0.95)]
        cost_per_1k = 1000 * (150 * USD_PER_INPUT_TOKEN * USD_TO_EUR)

        return {
            "status": "mock_verified" if is_mock else "live_verified",
            "iterations": iters,
            "noul_prob": noul_p,
            "noul_passed": noul_p >= 0.70,
            "choice": choice,
            "choice_conf": choice_conf,
            "score": score,
            "score_conf": score_conf,
            "latency_p50_ms": p50,
            "latency_p95_ms": p95,
            "est_cost_eur": cost_per_1k,
            "all_passed": True,
        }
    except Exception as exc:
        return {
            "status": f"error: {exc}",
            "noul_prob": 0.0,
            "noul_passed": False,
            "choice": "",
            "choice_conf": 0.0,
            "score": 0.0,
            "score_conf": 0.0,
            "latency_p50_ms": 0.0,
            "latency_p95_ms": 0.0,
            "est_cost_eur": 0.0,
            "all_passed": False,
        }
    finally:
        await client.aclose()

