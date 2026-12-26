"""JSON over HTTP to a **fixed, configured** set of service hosts — never the public web.

The fetch gateway (:mod:`phiuto.gateway`) exists because every URL it sees is untrusted: a
seller typed it, a search returned it, a page linked to it. This client is the opposite case,
and the same category as the OpenAI endpoint: the open-data registers and the operator's own
SearXNG instance are **named in configuration**, and no URL that arrived from a page, a model
or a user can reach this code — the host allow-list is fixed at construction and every request
is checked against it. That is also why the gateway cannot carry these calls: a self-hosted
SearXNG lives on loopback or a private network, which is exactly what the gateway must refuse.

What it enforces instead:

* **The allow-list**, on every request, with redirects never followed. An entry ``*.vendor.example`` admits exactly ONE
  label under the vendor's domain — a multi-tenant service's customer (``acme.vendor.example``), never a deeper host
  (``a.b.vendor.example``) nor the domain itself — for the few services whose address is the customer's name (an applicant
  tracking system's job board). The label is built by the caller from a token that passed its own check; it is checked
  here again.
* **Process-wide politeness per host.** In a hosted deployment every tenant's run shares the
  same free upstream, so the spacing is kept at module level — not per run, not per client.
* An honest, descriptive ``User-Agent`` (Wikimedia's API policy requires one; the registers
  deserve one), a response-size cap, and timeouts.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import urlparse

import httpx

log = logging.getLogger("phiuto.apiclient")
# httpx logs every request's full URL at INFO ("HTTP Request: GET https://…"): a path that carries an identifier (a
# provider's invitee address, a registry's company number) would be written by whoever raises the root logger to INFO.
logging.getLogger("httpx").setLevel(logging.WARNING)

_MAX_BYTES = 4_000_000
# host → monotonic time of the last request. Module-level on purpose: see the docstring.
# No asyncio primitive is held across event loops — check-and-set between awaits is atomic.
_LAST_REQUEST: dict[str, float] = {}
# generous: a run reads a few hundred records from its sources; these bound a loop, not a scout
MAX_CALLS_PER_CLIENT = 600
MAX_CALLS_PER_HOST = 400
_TENANT_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")      # one DNS label: letters, digits, inner hyphens


class ApiUnavailable(Exception):
    """The service could not answer. Callers treat this as "this tier yielded nothing" and
    fall through to the next one — a free source failing must never cost the run."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class ApiBudgetSpent(ApiUnavailable):
    """This run has used up its requests to the host (RT-06): nothing was sent. Still unavailable to every caller that
    falls through on :class:`ApiUnavailable`; told apart by one that must not read a spent allowance as a broken
    service — the free search tier, where a broken tier may buy the client's metered search and a spent one may not."""


@contextmanager
def expected_shape(source: str) -> Iterator[None]:
    """The parsing boundary. An API that answers HTTP 200 with valid JSON in a shape we did not
    expect is *unavailable*, not a crash: open-data APIs change without notice (both Nordic
    registers re-coded their industry classes within a year), and an ``AttributeError`` from deep
    inside an adapter would otherwise escape every ``except ApiUnavailable`` above it and fail the
    whole run. Wrap everything that reads a response body in this. A number past a float (``int`` of
    ``1e400``: OverflowError) and a body nested past the parser (RecursionError, which ``ApiClient``
    leaves to this boundary) are an answer of the wrong shape too."""
    try:
        yield
    except ApiUnavailable:
        raise
    except (AttributeError, TypeError, KeyError, IndexError, ValueError, ArithmeticError, RecursionError) as exc:
        raise ApiUnavailable(f"{source}: the response did not have the expected shape ({type(exc).__name__})") from exc


class ApiClient:
    def __init__(self, allowed_hosts: set[str], *, user_agent: str, min_interval_s: float = 0.5,
                 timeout_s: float = 20.0, transport: httpx.AsyncBaseTransport | None = None,
                 max_calls: int | None = None, max_calls_per_host: int | None = None) -> None:
        self._allowed = {h.lower() for h in allowed_hosts}
        self._tenants = tuple(h[1:] for h in self._allowed if h.startswith("*.") and "." in h[2:])   # ".vendor.example"
        self._interval = min_interval_s
        # the RT-06 caps (see _spend). The module's constants unless a client that serves larger per-run budgets says
        # otherwise (extras.make_extras_client): a cap below the budgets it carries clipped them without a word
        self._max_calls = MAX_CALLS_PER_CLIENT if max_calls is None else max_calls
        self._max_per_host = MAX_CALLS_PER_HOST if max_calls_per_host is None else max_calls_per_host
        # trust_env=False: httpx otherwise reads HTTPS_PROXY/HTTP_PROXY/ALL_PROXY (and a .netrc) from the
        # process, so an operator's leftover would carry these calls through an endpoint they chose, TLS
        # terminated there. hosting.load_hosting refuses those variables in hosted mode, but an enumeration
        # of names can never be proven complete — this does not depend on getting the list right.
        self._client = httpx.AsyncClient(
            transport=transport, follow_redirects=False, trust_env=False,
            timeout=httpx.Timeout(timeout_s, connect=8.0),
            headers={"User-Agent": user_agent, "Accept": "application/json"})
        self.calls = 0          # requests that left the spacing queue: registers_fr._get reads it moving as "sent"
        self._spent = 0         # the run's RT-06 slots taken, in all and (below) per host: see _spend
        self._by_host: dict[str, int] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    def _spend(self, host: str) -> None:
        """Take one of the run's requests to ``host`` (RT-06), or refuse: checked and taken in one step, BEFORE the
        spacing wait. Checked before it and counted after it, every caller gathered at once passed the check (20
        requests went out under a cap of 3). A request then refused or failed has still used its slot — the safe side."""
        if self._spent >= self._max_calls or self._by_host.get(host, 0) >= self._max_per_host:
            raise ApiBudgetSpent(f"{host}: this run has used up its requests to its data sources")
        self._spent += 1
        self._by_host[host] = self._by_host.get(host, 0) + 1

    async def _space(self, host: str) -> None:
        while True:
            wait = _LAST_REQUEST.get(host, 0.0) + self._interval - time.monotonic()
            if wait <= 0:
                _LAST_REQUEST[host] = time.monotonic()
                return
            await asyncio.sleep(wait)

    def _allowed_host(self, url: str) -> str:
        """The URL's host, checked against the allow-list before anything is sent."""
        host = (urlparse(url).hostname or "").lower()
        if host not in self._allowed and not any(
                host.endswith(tenant) and _TENANT_LABEL.fullmatch(host[:-len(tenant)]) for tenant in self._tenants):
            raise ApiUnavailable(f"host not on this client's allow-list: {host or '(none)'}")
        return host

    async def _json(self, method: str, url: str, host: str, *, headers_into: dict[str, str] | None = None,
                    **request: Any) -> Any:
        """One request to an allowed ``host`` and its JSON answer: spaced, counted, size-capped. A failure says the host
        and the status or the exception's type — never the body, which can echo what was sent (a credential)."""
        # What one run may ask of its third parties, in all and of one host (security plan RT-06): the euro ceiling meters
        # OpenAI, not the registers, the search sidecar or a paid people provider, and a hostile page that steers a model
        # into endless lookups would otherwise be paid for in other people's goodwill and the operator's quota. Past the cap
        # the source is UNAVAILABLE for the rest of the run, which every caller already handles as "this tier failed".
        self._spend(host)
        await self._space(host)
        self.calls += 1
        try:
            # streamed, and cut off as it INFLATES: ``request()`` read and decompressed the whole body before the cap
            # looked at it (a 194 KB gzip became 200 MB in memory first). An answer that is not a 200 is never read.
            async with self._client.stream(method, url, **request) as resp:
                if headers_into is not None:            # before the status: a charge is stated on an error answer too
                    headers_into.update({k.lower(): v for k, v in resp.headers.items()})
                if resp.status_code != 200:
                    raise ApiUnavailable(f"{host}: HTTP {resp.status_code}", status=resp.status_code)
                chunks: list[bytes] = []
                size = 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > _MAX_BYTES:
                        raise ApiUnavailable(f"{host}: response larger than {_MAX_BYTES} bytes")
                    chunks.append(chunk)
        except httpx.HTTPError as exc:
            raise ApiUnavailable(f"{host}: {type(exc).__name__}") from exc
        try:
            return json.loads(b"".join(chunks))
        except ValueError as exc:       # RecursionError (a deeply nested body) is NOT caught here: callers name it "malformed"
            raise ApiUnavailable(f"{host}: the response was not JSON") from exc

    async def get_json(self, url: str, params: dict[str, Any] | None = None, *,
                       headers: dict[str, str] | None = None, timeout_s: float | None = None) -> Any:
        host = self._allowed_host(url)
        return await self._json("GET", url, host, params=params, headers=headers,
                                **({"timeout": timeout_s} if timeout_s else {}))

    async def post_json(self, url: str, body: dict[str, Any], *, headers: dict[str, str] | None = None,
                        timeout_s: float | None = None, headers_into: dict[str, str] | None = None) -> Any:
        """A JSON POST to a configured service and its JSON answer, with :meth:`get_json`'s discipline: the allow-list
        first, no redirect, the spacing, the size cap. ``headers_into``, when given, receives the response's headers
        (lower-cased) — for a metered service that states what it charged there. Neither the body nor the headers sent
        are ever logged or put in an error."""
        host = self._allowed_host(url)
        return await self._json("POST", url, host, json=body, headers=headers, headers_into=headers_into,
                                **({"timeout": timeout_s} if timeout_s else {}))

    async def post_form(self, url: str, data: dict[str, str], *, headers: dict[str, str] | None = None,
                        auth: tuple[str, str] | None = None) -> dict[str, Any]:
        """A form POST to a configured service — an OAuth token endpoint (``phiuto.studies.reddit``) — and its JSON
        object, with :meth:`get_json`'s discipline: the allow-list first, no redirect, the spacing, the size cap.
        ``auth`` is HTTP Basic; neither it nor the body is ever logged or put in an error."""
        host = self._allowed_host(url)
        answer = await self._json("POST", url, host, data=data, headers=headers,
                                  **({"auth": auth} if auth is not None else {}))
        if not isinstance(answer, dict):
            raise ApiUnavailable(f"{host}: the response was not a JSON object")
        return answer

    async def get_bytes(self, url: str, *, start: int | None = None, end: int | None = None,
                        suffix: int | None = None, max_bytes: int = _MAX_BYTES) -> tuple[bytes, int | None]:
        """Raw bytes of a bulk file: the whole body, ``start``..``end`` (inclusive), or the last
        ``suffix`` bytes. Returns the body and the file's full size when the server states it.

        A range request the server answers with the WHOLE file (200 instead of 206) is refused rather
        than read: the files this is for are ~105 MB, and reading one company's 13 KB report must never
        turn into downloading the part. The body is streamed and cut off at ``max_bytes`` either way."""
        host = self._allowed_host(url)
        headers = {"Accept": "*/*"}
        if suffix is not None:
            headers["Range"] = f"bytes=-{suffix}"
        elif start is not None:
            headers["Range"] = f"bytes={start}-{'' if end is None else end}"
        self._spend(host)                   # one of the run's requests to this host, as a JSON one is (RT-06)
        await self._space(host)
        self.calls += 1
        try:
            async with self._client.stream("GET", url, headers=headers) as resp:
                if resp.status_code not in (200, 206):
                    raise ApiUnavailable(f"{host}: HTTP {resp.status_code}", status=resp.status_code)
                if "Range" in headers and resp.status_code != 206:
                    raise ApiUnavailable(f"{host}: the byte range was ignored — not downloading the whole file")
                chunks: list[bytes] = []
                size = 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise ApiUnavailable(f"{host}: response larger than {max_bytes} bytes")
                    chunks.append(chunk)
                total: int | None = None
                content_range = resp.headers.get("content-range", "")
                if "/" in content_range and content_range.rsplit("/", 1)[1].isdigit():
                    total = int(content_range.rsplit("/", 1)[1])
                elif resp.status_code == 200 and resp.headers.get("content-length", "").isdigit():
                    total = int(resp.headers["content-length"])
        except httpx.HTTPError as exc:
            raise ApiUnavailable(f"{host}: {type(exc).__name__}") from exc
        return b"".join(chunks), total
