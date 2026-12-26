"""TypeSafe Jev System One decision client for Phiuto.

Enforces zero-new-dependencies by using the already locked httpx library.
Integrates directly with Phiuto's cost_scope and Meter.

What the API takes and returns is TypeSafe's published contract (docs.typesafe.ai, read 2026-10-04): ``POST
/v1/systemone`` with a ``state`` and ``questions``; a **Choice** carries ``criteria`` as a map of option → description, a
**Score** carries ``criteria`` as an ordered list of level descriptions, a **Noul** an ``instructions`` string and,
optionally, ``criteria`` ``{true, false}``. Until 2026-10-04 this client sent ``options`` and ``levels`` — fields the API
does not know — so every Choice and Score answered HTTP 422 and the callers, which fail open by design, quietly ran
without them. :func:`wire_question` is the one place the wire shape is written, and it still reads the old keys.

A Noul is a probability, not a verdict (docs: "a value near 0.5 means the model gives yes and no similar probability").
Code decides what to do with it, and a middle band is a third answer — *unsure* — not a yes: see :func:`decide`.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Literal
from pydantic import BaseModel, Field
import httpx

from .llm import cost_scope, never_sent
from .redact import mask_personnummer, scrub
from .untrusted import withhold_instructions

log = logging.getLogger("phiuto.jev")

TYPESAFE_API_URL = "https://api.typesafe.ai/v1/systemone"

# Cost: $0.042 per 1M input tokens, $0.00 output tokens (docs.typesafe.ai, jev-1.13)
USD_PER_INPUT_TOKEN = 0.042 / 1_000_000
USD_TO_EUR = 0.92  # Synchronized with config.py

# The thresholds every caller reads a Noul with, named once. They are a starting point taken from the docs' own example
# (YES 0.8 / NO 0.2) and NOT calibrated on Phiuto's data — no labelled outcomes exist yet. Each decision a caller makes
# is emitted (``Ctx.emit_jev``) so they can be calibrated from a real run; moving them is a change here, in one place.
YES = 0.80
NO = 0.20
# A COMPANY is rejected outright (``qualify.assess_company``'s operating-company screen) only below this — stricter than NO,
# because a wrong reject loses a lead for good and nothing downstream revisits it, while an unsure answer costs one model call.
REJECT = 0.15

# The API accepts 64k tokens per request and 32k for the state plus the longest question; 4 characters a token is the
# usual English figure, and a page excerpt a caller sends is clipped to a few thousand characters long before that.
_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504, 529})   # 529 is TypeSafe's own "overloaded"
_REFUSED_STATUSES = frozenset({401, 403})
_ATTEMPTS = 3
_CIRCUIT_OPENS_AFTER = 5          # requests that failed after every retry, in a row, before the run stops asking
_MAX_RETRY_AFTER_S = 2.0
_CONNECT_S = 3.0                  # the connect timeout, and the grace a whole attempt gets beyond ``timeout_s``
# What one run may ask of a third party that bills by the request and sees the page text (security plan D3: Jev is on
# before its terms are read, so what it can receive and how often is bounded here, not by the contract).
_MAX_REQUESTS_PER_RUN = 400
_MAX_IN_FLIGHT = 8
_MAX_BODY_BYTES = 1_000_000       # a whole System One answer is a few KB; anything larger is not one

Decision = Literal["yes", "no", "unsure"]


def decide(probability: float, *, yes: float = YES, no: float = NO) -> Decision:
    """A Noul read the way the docs read it: a clear yes, a clear no, or *unsure* — which the caller answers with the
    stronger, slower check it had before Jev, never with a guess."""
    return "yes" if probability >= yes else "no" if probability <= no else "unsure"


class JevError(RuntimeError):
    """The request was refused or malformed: a bad key (401/403) or a question the API rejects (422). Not retried."""


class JevUnavailable(JevError):
    """The service could not answer after every retry, or the run has stopped asking it. Callers treat it as "Jev
    did not decide" and run the check they had before."""


def _masked(state: Any) -> Any:
    if isinstance(state, str):
        # a line addressed to a model is withheld here, whichever seam sent the text (security plan jev-01): Jev is a
        # classifier, but its answers drive gates, and a page chooses its own words
        return withhold_instructions(mask_personnummer(state))[0]
    if isinstance(state, dict):
        return {k: _masked(v) for k, v in state.items()}
    if isinstance(state, (list, tuple)):
        return [_masked(v) for v in state]
    return state


def wire_question(question: dict[str, Any]) -> dict[str, Any]:
    """One question as the API reads it. A Choice's ``options`` (a list, or a map with descriptions) become
    ``criteria`` as a map; a Score's ``levels`` become ``criteria`` as a list — the keys this client used to send, which
    the API answers with 422. Everything else passes through untouched."""
    wire = dict(question)
    options, levels = wire.pop("options", None), wire.pop("levels", None)
    if wire.get("type") == "choice" and "criteria" not in wire and options is not None:
        wire["criteria"] = dict(options) if isinstance(options, dict) else {str(o): None for o in options}
    if wire.get("type") == "score" and "criteria" not in wire and levels is not None:
        wire["criteria"] = list(levels)
    return wire


class JevChoiceResult(BaseModel):
    type: Literal["choice"] = "choice"
    choice: str
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float = Field(1.0, ge=0.0, le=1.0, allow_inf_nan=False, strict=True)


class JevScoreResult(BaseModel):
    type: Literal["score"] = "score"
    score: float = Field(allow_inf_nan=False)       # a vendor's NaN or infinity is no score (it would reach a JSON column)
    legend: dict[str, str] = Field(default_factory=dict)
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float = Field(1.0, ge=0.0, le=1.0, allow_inf_nan=False, strict=True)


class JevNoulResult(BaseModel):
    type: Literal["noul"] = "noul"
    # calibrated probability; a vendor's 7.5 is not one, nor — strict, a real number only — ``true`` (a lax float reads it
    # as 1.0, a clear yes) or the string "0.9"
    noul: float = Field(ge=0.0, le=1.0, allow_inf_nan=False, strict=True)


class JevResponse(BaseModel):
    model: str
    answers: dict[str, JevChoiceResult | JevScoreResult | JevNoulResult]
    latency_ms: float = 0.0
    input_tokens: int = 0       # what TypeSafe billed (``usage.input_tokens``); 0 when the response carried none


class JevClient:
    """Async, zero-dependency client for Jev System One evaluation. One per run; it stops asking when the service has
    failed :data:`_CIRCUIT_OPENS_AFTER` requests in a row, or when the key is refused."""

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
        self._failed_in_a_row = 0
        self._refused = False
        self._requests = 0
        self._slots = asyncio.Semaphore(_MAX_IN_FLIGHT)
        # the model version the service says answered the last request ("jev-latest" is a moving alias): written on every
        # decision event (``Ctx.emit_jev``), so a thresholds-were-calibrated-on-X question can be answered from the ledger
        self.model_seen = ""

    @property
    def available(self) -> bool:
        return (not self._refused and self._failed_in_a_row < _CIRCUIT_OPENS_AFTER
                and self._requests < _MAX_REQUESTS_PER_RUN)

    async def client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                transport=self._transport,
                trust_env=False,            # no proxy or CA variable from the environment re-routes the bearer key
                follow_redirects=False,
                timeout=httpx.Timeout(self.timeout_s, connect=_CONNECT_S),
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
        """Execute a multi-question System One evaluation against state in a single pass. Every question of one request
        sees the same state and is answered in parallel, so a caller with several things to ask of one text asks them
        here, in one call."""
        if not self.api_key:
            raise ValueError("TypeSafe API key not configured")
        if not self.available:
            raise JevUnavailable("Jev is not being asked any more this run "
                                 + ("(the key was refused)" if self._refused
                                    else "(it reached its request cap or failed several requests in a row)"))
        if meter is not None and getattr(meter, "exhausted", False):
            raise JevUnavailable("Jev is not asked once the run's budget is spent")
        self._requests += 1
        # a sole trader's personnummer on a page must not leave for a processor whatever seam sent it (review int-05)
        state = _masked(state)

        payload = {
            "model": model,
            "state": state,
            "questions": {name: wire_question(q) for name, q in questions.items()},
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Phiuto-Scout/1.0",
        }

        start = time.perf_counter()
        http_client = await self.client()

        last_exc: Exception | None = None
        for attempt in range(_ATTEMPTS):
            wait = 0.15 * (2 ** attempt)
            try:
                async with self._slots:
                    resp = await self._post(http_client, payload, headers)
            except httpx.RequestError as exc:   # transport, timeout, and a body that will not decode (DecodingError)
                last_exc = exc
                if not never_sent(exc):     # sent and never read: TypeSafe may have billed it
                    self._book({}, payload, meter)
            else:
                status = resp.status_code
                if status == 200:
                    data: Any = None
                    try:
                        data = resp.json()
                    except (ValueError, RecursionError):   # a 200 that is not JSON (a proxy's page, a truncated body, a
                        last_exc = ValueError("HTTP 200 with a body that is not JSON")   # body nested past the parser) fails
                    else:
                        if not isinstance(data, dict):             # a JSON list or a bare number is not an answer either
                            last_exc = ValueError("HTTP 200 with JSON that is not an object")
                        elif (not isinstance(data.get("answers") or {}, dict)
                              or not isinstance(data.get("model", model), str)):
                            # checked BEFORE _answered clears the failure count: ``answers`` as a list raised
                            # AttributeError there, after the reset and before the booking — a failure that counted as
                            # a success, and a billed request booked nowhere
                            last_exc = ValueError("HTTP 200 with an answer that is not in System One's shape")
                        else:
                            return self._answered(data, payload, model, start, meter)
                    # a 200 was billed whatever it held: booked (its own usage, else the estimate) before it is retried
                    self._book(data if isinstance(data, dict) else {}, payload, meter)
                elif status in _REFUSED_STATUSES:
                    self._refused = True
                    raise JevError(f"HTTP {status}: the TypeSafe key was refused")
                elif status not in _RETRY_STATUSES:
                    # 422 and the like: OUR request is wrong, and asking again will not change it. The status and the
                    # offending field are named; the state, which may be a page's text, is not.
                    raise JevError(f"HTTP {status}: {scrub(resp.text[:160])}")
                else:
                    if status >= 500:           # it may have run before it failed: booked, as a lost answer is
                        self._book({}, payload, meter)
                    last_exc = httpx.HTTPStatusError(f"HTTP {status}: {scrub(resp.text[:120])}", request=resp.request,
                                                     response=resp)
                    try:
                        wait = min(_MAX_RETRY_AFTER_S, float(resp.headers.get("retry-after", wait)))
                    except ValueError:
                        pass
            if attempt < _ATTEMPTS - 1:         # no sleep after the last attempt: there is nothing left to wait for
                await asyncio.sleep(wait)

        self._failed_in_a_row += 1
        if not self.available:
            log.warning("Jev failed %s requests in a row — it is not asked again this run", self._failed_in_a_row)
        raise JevUnavailable(f"Jev evaluation failed after {_ATTEMPTS} attempts: {last_exc}")

    async def _post(self, http_client: httpx.AsyncClient, payload: dict[str, Any], headers: dict[str, str]) -> httpx.Response:
        """One POST whose body is read up to :data:`_MAX_BODY_BYTES` and no further: a slow-drip or endless answer from a
        third party is a failed attempt, not an unbounded read."""
        try:
            # httpx's timeouts are per read: a body dripped a byte at a time never trips them, so the whole attempt has a
            # deadline of its own — the time to answer, and to connect
            async with asyncio.timeout(self.timeout_s + _CONNECT_S):
                async with http_client.stream("POST", self.base_url, json=payload, headers=headers) as resp:
                    body = bytearray()
                    async for chunk in resp.aiter_bytes():
                        body += chunk
                        if len(body) > _MAX_BODY_BYTES:
                            raise httpx.TransportError("the answer is larger than any System One answer is")
                    return httpx.Response(resp.status_code, headers={k: v for k, v in resp.headers.items()
                                                                     if k.lower() not in {"content-encoding", "content-length"}},
                                          content=bytes(body), request=resp.request)
        except TimeoutError as exc:             # asyncio's own (httpx raises its own timeout types, caught as RequestError)
            raise httpx.ReadTimeout("the answer did not finish within the attempt's deadline") from exc

    def _answered(self, data: dict[str, Any], sent: str | dict[str, Any], model: str, start: float,
                  meter: Any) -> JevResponse:
        """A 200 in System One's shape (checked by the caller): parse it, and book what TypeSafe says it billed."""
        self._failed_in_a_row = 0
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        parsed_answers: dict[str, Any] = {}
        for q_name, ans_data in (data.get("answers") or {}).items():
            ans_type = ans_data.get("type") if isinstance(ans_data, dict) else None
            try:
                if ans_type == "choice":
                    parsed_answers[q_name] = JevChoiceResult(**ans_data)
                elif ans_type == "score":
                    parsed_answers[q_name] = JevScoreResult(**ans_data)
                elif ans_type == "noul":
                    parsed_answers[q_name] = JevNoulResult(**ans_data)
                else:
                    log.warning("Unknown answer type %s for question %s", ans_type, q_name)
            except (TypeError, ValueError) as exc:     # one malformed answer must not cost the others
                log.warning("Jev answer %s did not have the expected shape (%s)", q_name, type(exc).__name__)

        billed_in = self._book(data, sent, meter)
        self.model_seen = re.sub(r"[^A-Za-z0-9._:\-]", "", str(data.get("model", model)))[:60]      # a vendor's string, tamed
        return JevResponse(model=data.get("model", model), answers=parsed_answers, latency_ms=elapsed_ms,
                           input_tokens=billed_in)

    @staticmethod
    def _book(data: dict[str, Any], sent: str | dict[str, Any], meter: Any) -> int:
        """Book one billed request — what TypeSafe says it billed, else the estimate — and return the input tokens it
        stated (0 when none). ``sent`` is the request as sent (state AND questions): what a vendor's own token count is
        checked against, so a question-heavy request is not booked short."""
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        sent_str = sent if isinstance(sent, str) else str(sent)
        estimate = len(sent_str) // 4 + 100
        try:
            billed_in = int(usage.get("input_tokens") or 0)
        except (TypeError, ValueError, OverflowError):
            billed_in = 0
        ceiling = max(estimate * 4, 4000)
        if billed_in > ceiling:
            log.warning("Jev billed %d input tokens for a request of about %d: booked at %d", billed_in, estimate, ceiling)
        billed_in = max(0, min(billed_in, ceiling))      # a vendor's own number is trusted only so far
        tokens_in = billed_in or estimate                        # the estimate only when the response said nothing
        cost_eur = tokens_in * USD_PER_INPUT_TOKEN * USD_TO_EUR
        try:
            billed_out = max(0, min(int(usage.get("output_tokens") or 0), 100_000))
        except (TypeError, ValueError, OverflowError):
            billed_out = 0
        if meter:
            meter.note_spend("jev.evaluate", tokens_in, billed_out, cost_eur, scope=cost_scope.get())
        return billed_in

    async def evaluate_nouls(
        self,
        state: str | dict[str, Any],
        propositions: dict[str, str | tuple[str, dict[str, str]]],
        *,
        model: str = "jev-latest",
        meter: Any = None,
    ) -> dict[str, float]:
        """Several yes/no questions about ONE state in one request — the pattern the docs call speculative fan-out. A
        proposition is its instruction, or ``(instruction, {"true": …, "false": …})`` where the boundary is subtle.
        Returns the probability of each answered one; a proposition the API did not answer is simply absent."""
        questions: dict[str, dict[str, Any]] = {}
        for name, prop in propositions.items():
            instructions, criteria = (prop, None) if isinstance(prop, str) else prop
            questions[name] = {"type": "noul", "instructions": instructions, **({"criteria": criteria} if criteria else {})}
        res = await self.evaluate(state, questions, model=model, meter=meter)
        return {name: ans.noul for name, ans in res.answers.items() if isinstance(ans, JevNoulResult)}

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
        options: list[str] | dict[str, str | None],
        *,
        instruction: str = "",
        model: str = "jev-latest",
        meter: Any = None,
    ) -> tuple[str, float]:
        """Convenience method to evaluate a categorical choice. ``options`` is a list of names, or a map of name →
        description (the model reads both, so a description that separates the options sharpens the answer)."""
        if not options:
            raise ValueError("options must not be empty")
        q: dict[str, Any] = {"type": "choice", "options": options,
                             "instructions": instruction or "Choose the option that best fits the state."}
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
        q: dict[str, Any] = {"type": "score", "levels": levels,
                             "instructions": instruction or "Rate the state against the levels."}
        res = await self.evaluate(state, {"score": q}, model=model, meter=meter)
        ans = res.answers.get("score")
        if isinstance(ans, JevScoreResult):
            return ans.score, ans.confidence
        raise ValueError("Expected score result from Jev")


def note(ctx: Any, seam: str, target: str, started: float, verdict: str, confidence: float | None = None) -> None:
    """One decision into the run's ledger (``Ctx.emit_jev``): the seam, a domain (``"-"`` where the question is not about
    a company), the seconds since ``started`` (a ``time.monotonic()`` reading), the verdict and the service's own
    confidence. Metrics only, never a name (identity/12 R6). A caller without a ledger (a test's stand-in) is skipped; and
    it never raises: telemetry must not cost a decision."""
    emit = getattr(ctx, "emit_jev", None)
    if emit is None:
        return
    try:
        emit(seam, target or "-", (time.monotonic() - started) * 1000.0, str(verdict)[:60],
             confidence=None if confidence is None else round(float(confidence), 3))
    except Exception as exc:                 # noqa: BLE001 — telemetry
        log.debug("Jev decision not logged (%s)", type(exc).__name__)


_TABLE_CHUNK = 12


async def noul_table(jev: Any, label: str, rows: dict[str, dict[str, str]], question: str, *, meter: Any = None,
                     chunk: int = _TABLE_CHUNK) -> dict[str, float]:
    """One yes/no question asked of every row of a table, ``chunk`` rows to a request: the state is ``{label: rows}``
    and each row's question is ``question`` with ``{ref}`` replaced by ``label.row_id`` — the pattern
    ``adaptive.rank_list_pages`` uses, which spends one request for twelve rows where a loop spent twelve. A chunk the
    service could not answer leaves its rows out of the result (the caller keeps what it had); chunks run together, up to
    the client's own in-flight limit. Rows are short, structured and one kind: TypeSafe's own caution is that accuracy
    falls with irrelevant context, which is why a table is chunked and not sent whole."""
    if jev is None or not rows:
        return {}
    ids = list(rows)
    parts = [ids[i:i + max(1, chunk)] for i in range(0, len(ids), max(1, chunk))]

    async def ask(part: list[str]) -> dict[str, float]:
        try:
            return await jev.evaluate_nouls({label: {rid: rows[rid] for rid in part}},
                                            {rid: question.format(ref=f"{label}.{rid}") for rid in part}, meter=meter)
        except Exception as exc:             # noqa: BLE001 — a failed chunk is "not judged", never a failed run
            log.warning("Jev table question not answered (%s)", type(exc).__name__)
            return {}

    out: dict[str, float] = {}
    for answered in await asyncio.gather(*(ask(part) for part in parts)):
        out.update({rid: p for rid, p in answered.items() if rid in rows})
    return out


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
            "all_passed": noul_p >= 0.70 and choice == "operating_company" and score >= 1.0,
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

