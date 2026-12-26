"""Search providers reached with a key — Linkup and Mojeek — behind the :class:`websearch.WebSearch` seam (ADR-0026).

Both are OFF unless the operator configures a key, both are local-mode only (``hosting``), and both are PAID: discovery
asks them only for what the free tiers could not supply, under the run's query cap, its euro ceiling and
``PHIUTO_PAID_SEARCH``. What comes back is what every search result is here: a lead to fetch, never a fact.

Neither provider has been called live from this code: the request and answer shapes, and the codes for "nothing found"
and "out of credit", are taken from their documentation.

Each client is pinned to its one host, follows no redirect and reads no proxy from the environment
(:class:`apiclient.ApiClient`). Mojeek takes its key in the query string, so no URL of a request is ever logged, stored
or chained into an exception.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import httpx

from .apiclient import ApiBudgetSpent, ApiClient, ApiUnavailable, expected_shape
from .gateway import DENY_HOSTS
from .llm import Meter, _strip_tracking
from .urls import registrable_domain
from .websearch import PROFILE_HOST, TimeRange, WebResult, WebSearch

log = logging.getLogger("phiuto.searchapis")

LINKUP_HOST = "api.linkup.so"
MOJEEK_HOST = "api.mojeek.com"
_LINKUP_URL = f"https://{LINKUP_HOST}/v1/search"
_MOJEEK_URL = f"https://{MOJEEK_HOST}/search"
_MAX_ANSWER = 2_000_000
_SNIPPET_CHARS = 500
_DAYS = {"day": 1, "week": 7, "month": 31, "year": 366}
_FAILURES_CLOSE = 3
# Mojeek boosts a language and a region: the region its language is mostly written in
_MOJEEK_REGION = {"sv": "SE", "nb": "NO", "nn": "NO", "no": "NO", "fi": "FI", "da": "DK", "de": "DE", "fr": "FR",
                  "nl": "NL", "es": "ES", "it": "IT", "pl": "PL"}
# words in Mojeek's error text that mean "not again this run" — the text itself is never kept: it can echo the query
_MOJEEK_SPENT = re.compile(r"limit|credit|quota|key|access|subscription|forbidden|denied", re.IGNORECASE)


class ProviderClosed(ApiUnavailable):
    """The provider will answer nothing more this run: the key was refused, or the credit or the day's allowance is used
    up. Never retried."""


class _Api(ApiClient):
    """:class:`ApiClient`, for a service that says what went wrong in the body of an answer that is not a 200. The same
    discipline — the allow-list first, no redirect, the run's request cap, the spacing, a size cap — and the same silence:
    nothing sent or received is ever logged or put in an error."""

    async def answer(self, method: str, url: str, **request: Any) -> tuple[int, Any]:
        """``(status, parsed JSON or None)``."""
        host = self._allowed_host(url)
        self._spend(host)
        await self._space(host)
        self.calls += 1
        try:
            async with self._client.stream(method, url, **request) as resp:
                chunks: list[bytes] = []
                size = 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > _MAX_ANSWER:
                        raise ApiUnavailable(f"{host}: response larger than {_MAX_ANSWER} bytes")
                    chunks.append(chunk)
                status = resp.status_code
        except httpx.HTTPError as exc:
            # ``from None``: an httpx error carries the request, and with it the address asked — Mojeek's key is in it
            raise ApiUnavailable(f"{host}: {type(exc).__name__}") from None
        try:
            return status, json.loads(b"".join(chunks))
        except (ValueError, RecursionError):
            return status, None


def _kept(url: str, keep_profiles: bool, keep_hosts: frozenset[str]) -> bool:
    """An address worth returning: http(s), and not on a host the gateway refuses (``Searxng._parse``'s rule)."""
    if not url.startswith(("http://", "https://")):
        return False
    domain = registrable_domain(url)
    return domain not in DENY_HOSTS or (keep_profiles and domain == PROFILE_HOST) or domain in keep_hosts


def _results(name: str, rows: list[tuple[str, str, str, str]], max_results: int, keep_profiles: bool,
             keep_hosts: frozenset[str]) -> list[WebResult]:
    """``(url, title, snippet, published)`` rows as results, each carrying the provider's name."""
    out: list[WebResult] = []
    seen: set[str] = set()
    for url, title, snippet, published in rows:
        url = _strip_tracking(url)
        if url in seen or not _kept(url, keep_profiles, keep_hosts):
            continue
        seen.add(url)
        out.append(WebResult(url=url, title=title.strip(), snippet=snippet.strip()[:_SNIPPET_CHARS], engines=(name,),
                             published=published[:10] if re.match(r"\d{4}-\d\d-\d\d", published) else ""))
        if len(out) >= max_results:
            break
    return out


class Linkup:
    """``api.linkup.so`` — POST ``/v1/search``, raw results (``outputType: searchResults``)."""

    name = "linkup"

    def __init__(self, key: str, *, user_agent: str, transport: httpx.AsyncBaseTransport | None = None,
                 min_interval_s: float = 0.2) -> None:
        self._headers = {"Authorization": f"Bearer {key}"}
        self._api = _Api({LINKUP_HOST}, user_agent=user_agent, min_interval_s=min_interval_s, timeout_s=30.0,
                         transport=transport)

    async def aclose(self) -> None:
        await self._api.aclose()

    async def search(self, query: str, *, language: str = "", time_range: TimeRange = "", news: bool = False,
                     max_results: int = 10, keep_profiles: bool = False, keep_hosts: frozenset[str] = frozenset(),
                     page: int = 1, applied: dict[str, str] | None = None) -> list[WebResult]:
        if page > 1:
            return []                               # the API has no pages: a second one would be the first again
        body: dict[str, Any] = {"q": query, "depth": "standard", "outputType": "searchResults",
                                "maxResults": max(1, min(max_results, 20)), "maxTokensPerSnippet": 300}
        excluded = sorted(DENY_HOSTS - keep_hosts - ({PROFILE_HOST} if keep_profiles else set()))
        if excluded:
            body["excludeDomains"] = excluded
        if time_range in _DAYS:
            body["fromDate"] = (date.today() - timedelta(days=_DAYS[time_range])).isoformat()
        # one request, never a second: the caller counted and booked one (``KeyedSearch``)
        status, data = await self._api.answer("POST", _LINKUP_URL, json=body, headers=self._headers)
        if status != 200:
            error = data.get("error") if isinstance(data, dict) else None
            code = str(error.get("code") or "") if isinstance(error, dict) else ""
            if status == 400 and code == "SEARCH_QUERY_NO_RESULT":
                return []
            if status in (401, 403):
                raise ProviderClosed(f"{LINKUP_HOST}: the key was refused (HTTP {status})", status=status)
            if code == "INSUFFICIENT_FUNDS_CREDITS":
                raise ProviderClosed(f"{LINKUP_HOST}: out of credit", status=status)
            raise ApiUnavailable(f"{LINKUP_HOST}: HTTP {status}", status=status)
        with expected_shape("Linkup"):
            rows = [(str(r.get("url") or ""), str(r.get("name") or ""), str(r.get("content") or ""),
                     str(r.get("publishedAt") or ""))
                    for r in data["results"] if isinstance(r, dict) and r.get("type") != "image"]
        return _results(self.name, rows, max_results, keep_profiles, keep_hosts)


class Mojeek:
    """``api.mojeek.com`` — GET ``/search`` with ``fmt=json``, an index of its own. The key is a query parameter."""

    name = "mojeek"

    def __init__(self, key: str, *, user_agent: str, transport: httpx.AsyncBaseTransport | None = None,
                 min_interval_s: float = 0.25) -> None:
        self._key = key
        self._api = _Api({MOJEEK_HOST}, user_agent=user_agent, min_interval_s=min_interval_s, timeout_s=20.0,
                         transport=transport)

    async def aclose(self) -> None:
        await self._api.aclose()

    async def search(self, query: str, *, language: str = "", time_range: TimeRange = "", news: bool = False,
                     max_results: int = 10, keep_profiles: bool = False, keep_hosts: frozenset[str] = frozenset(),
                     page: int = 1, applied: dict[str, str] | None = None) -> list[WebResult]:
        count = max(1, min(max_results, 20))
        params: dict[str, str] = {"q": query, "api_key": self._key, "fmt": "json", "t": str(count),
                                  "s": str((max(1, page) - 1) * count + 1), "date": "1"}
        code = language.split("-")[0].lower()
        if re.fullmatch(r"[a-z]{2}", code):
            params |= {"lb": code.upper(), "lbb": "100"}
            if code in _MOJEEK_REGION:
                params |= {"rb": _MOJEEK_REGION[code], "rbb": "10"}
        if time_range in _DAYS:
            params["since"] = (date.today() - timedelta(days=_DAYS[time_range])).strftime("%Y%m%d")
        status, data = await self._api.answer("GET", _MOJEEK_URL, params=params)
        if status in (401, 403):
            raise ProviderClosed(f"{MOJEEK_HOST}: the key was refused (HTTP {status})", status=status)
        if status != 200:
            raise ApiUnavailable(f"{MOJEEK_HOST}: HTTP {status}", status=status)
        with expected_shape("Mojeek"):
            answer = data["response"]
            said = str(answer["status"])
        if said != "OK":                            # errors, the day's limit among them, arrive here with HTTP 200
            if _MOJEEK_SPENT.search(said):
                raise ProviderClosed(f"{MOJEEK_HOST}: the key, the credit or the day's limit was refused", status=200)
            raise ApiUnavailable(f"{MOJEEK_HOST}: the search was not answered", status=200)
        with expected_shape("Mojeek"):
            rows = [(str(r.get("url") or ""), str(r.get("title") or ""), str(r.get("desc") or ""),
                     str(r.get("pdate") or r.get("date") or "")) for r in answer.get("results") or []
                    if isinstance(r, dict)]
        return _results(self.name, rows, max_results, keep_profiles, keep_hosts)


@dataclass
class KeyedSearch:
    """One run's keyed providers, first configured first: a hard cap on queries, each request's cost booked against the
    run's euro ceiling BEFORE it is sent, and a provider that said it will answer nothing more is not asked again. The
    second provider is asked only when the first could not answer. Never raises."""

    providers: list[tuple[WebSearch, float]]             # a backend and what one request to it costs, in EUR
    cap: int = 60
    used: int = 0
    answered: int = 0                   # requests a provider answered, and those sent that got no answer
    failures: int = 0
    closed: dict[str, str] = field(default_factory=dict)          # provider → why it is not asked again
    _failures: dict[str, int] = field(default_factory=dict)

    @property
    def names(self) -> list[str]:
        return [backend.name for backend, _eur in self.providers]

    @property
    def available(self) -> bool:
        return self.used < self.cap and any(name not in self.closed for name in self.names)

    @property
    def most_eur(self) -> float:
        """The most one run's requests can be booked at, for the estimate to say: the dearest open provider, up to the
        cap."""
        return self.cap * max((eur for backend, eur in self.providers if backend.name not in self.closed), default=0.0)

    async def search(self, query: str, *, meter: Meter, language: str = "") -> tuple[str, list[WebResult] | None]:
        """``(provider, results)``, or ``("", None)`` when nothing could be asked or nobody answered."""
        for backend, eur in self.providers:
            name = backend.name
            if name in self.closed:
                continue
            if self.used >= self.cap or meter.committed_eur + eur > meter.budget_eur:
                break
            # booked before the request leaves and never given back: whether a failed request is billed is the
            # provider's to say, and the run's ceiling is not the place to hope it is not
            self.used += 1
            meter.note_spend(f"search.{name}", 0, 0, eur, model=name)
            try:
                results = await backend.search(query, language=language)
            except (ProviderClosed, ApiBudgetSpent) as exc:
                self.failures += isinstance(exc, ProviderClosed)    # a spent allowance sends nothing: no failure
                self.closed[name] = str(exc)                # our own sentence: a host and a reason
                log.warning("keyed search stopped for this run: %s", exc)
            except Exception as exc:
                self.failures += 1
                self._failures[name] = self._failures.get(name, 0) + 1
                log.warning("keyed search failed: %s %s", name, type(exc).__name__)
                if self._failures[name] >= _FAILURES_CLOSE:
                    self.closed[name] = f"{name}: {_FAILURES_CLOSE} searches in a row failed"
            else:
                self.answered += 1
                self._failures[name] = 0
                return name, results
        return "", None


__all__ = ["KeyedSearch", "Linkup", "LINKUP_HOST", "Mojeek", "MOJEEK_HOST", "ProviderClosed"]
