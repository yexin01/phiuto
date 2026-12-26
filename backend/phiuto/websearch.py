"""``search.pattern`` — the free web-search tier (``identity/14`` §3.2).

The engine needs plain search results in three places: to find list pages and company sites
for the universe, to find dated press for signals, and to find a second source naming a
person. Until now each of those was a strong-model call with OpenAI's metered ``web_search``
tool attached — the most expensive thing the pipeline does, paid by the client, per company.

`SearXNG <https://github.com/searxng/searxng>`_ replaces the *searching*: an open-source
metasearch engine (AGPL-3.0) that the **operator** runs beside this backend, unmodified, as its
own service. It answers ``GET /search?q=…&format=json``, costs nothing per query, and needs no
account from the client. What comes back is treated exactly as the paid tool's output always
was: **a lead to fetch, never a fact** — every URL still goes through the gateway (SSRF rules,
deny-list, robots.txt, politeness) and every claim is still grounded on the fetched page.

Which upstream engines SearXNG queries is the operator's decision, made in its
``settings.yml`` and nowhere in this code — see ``backend/searxng/settings.yml`` and
``docs/adr/0010``: some engines are reached through an official API, others by reading result
pages, and ``identity/01`` has a position on the second kind.

Failure is an expected state, not an exception path: upstream engines rate-limit, an instance
restarts, and an instance whose engines are all suspended answers with nothing and says which did
not respond — a failure too, not "nothing found". A failed query returns no results, three failures
in a row open the circuit, and the caller falls through to the next tier; a minute later one query
finds out whether the tier is back.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Protocol
from urllib.parse import urlparse

from .apiclient import ApiBudgetSpent, ApiClient, ApiUnavailable, expected_shape
from .gateway import DENY_HOSTS
from .llm import _strip_tracking
from .urls import isolated_site, registrable_domain

log = logging.getLogger("phiuto.websearch")

TimeRange = Literal["", "day", "week", "month", "year"]
_CIRCUIT_OPENS_AFTER = 3
_CIRCUIT_PROBE_AFTER_S = 60.0       # how long an open circuit waits before one query may test the tier again
# LinkedIn: whose search results a caller may READ — a profile's title (research.profile_from_hits), a company's page
# (research.linkedin_company_page) — and never fetch. The one constant; research imports it (B5 REVISION 8).
PROFILE_HOST = "linkedin.com"
_EVERY_ENGINE_KNOWS = "Sweden"      # what any search engine that works at all finds something for


@dataclass(frozen=True)
class WebResult:
    url: str
    title: str = ""
    snippet: str = ""
    engines: tuple[str, ...] = ()
    published: str = ""        # ISO date when the engine reported one; "" otherwise

    @property
    def domain(self) -> str:
        """Whose address this is, as discovery keys a company (:func:`urls.isolated_site`)."""
        return isolated_site(self.url)

    @property
    def is_site_root(self) -> bool:
        """A result that points at a site's front door (``/``, ``/en``, ``/sv/``) — the shape of
        a company's own homepage, as opposed to an article or a list buried in a path."""
        parts = [p for p in urlparse(self.url).path.split("/") if p]
        return len(parts) == 0 or (len(parts) == 1 and len(parts[0]) <= 5 and "." not in parts[0])


class WebSearch(Protocol):
    """What the pipeline depends on. SearXNG is one implementation; a test fake is another."""

    name: str

    async def search(self, query: str, *, language: str = "", time_range: TimeRange = "",
                     news: bool = False, max_results: int = 10, keep_profiles: bool = False,
                     keep_hosts: frozenset[str] = frozenset(), page: int = 1,
                     applied: dict[str, str] | None = None) -> list[WebResult]: ...

    async def aclose(self) -> None: ...


class _EnginesDown(ApiUnavailable):
    """SearXNG answered, with nothing, while most of its engines were not responding."""


def _engines_of(row: dict[str, Any]) -> list[str]:
    return [str(engine) for engine in row.get("engines") or [row.get("engine")] if engine]


class Searxng:
    name = "searxng"

    def __init__(self, base_url: str, *, user_agent: str, min_interval_s: float = 1.0,
                 timeout_s: float = 15.0, transport: object | None = None) -> None:
        self.base = base_url.rstrip("/")
        host = (urlparse(self.base).hostname or "").lower()
        if not host:
            raise ValueError(f"PHIUTO_SEARXNG_URL is not a URL: {base_url!r}")
        self._api = ApiClient({host}, user_agent=user_agent, min_interval_s=min_interval_s,
                              timeout_s=timeout_s, transport=transport)  # type: ignore[arg-type]
        self.unresponsive: dict[str, str] = {}     # engine → why, as SearXNG reported it
        self._answering: dict[bool, set[str]] = {False: set(), True: set()}    # engines that found something, by news or not
        self._checking = asyncio.Lock()

    async def aclose(self) -> None:
        await self._api.aclose()

    async def search(self, query: str, *, language: str = "", time_range: TimeRange = "",
                     news: bool = False, max_results: int = 10, keep_profiles: bool = False,
                     keep_hosts: frozenset[str] = frozenset(), page: int = 1,
                     applied: dict[str, str] | None = None) -> list[WebResult]:
        """``applied``, when given, is told the time range the answer was really asked with — "" once the range was
        dropped below — so the record of the search (``RunSearch.on_search``) does not name a range its answer never had."""
        params = {"pageno": str(max(1, page))}
        if language:
            params["language"] = language
        if time_range:
            params["time_range"] = time_range
        data, silent = await self._ask(query, news, params)
        with expected_shape("SearXNG"):
            results = self._parse(data, max_results, keep_profiles, keep_hosts)
        if not results and time_range:
            # SearXNG skips every engine that does not support a time range, and the open-index engines of Profile A
            # (Wikipedia, Wikidata, Mwmbl) support none: the query is answered with nothing, not an error. Ask again
            # without the range, free, rather than report "nothing found" for a question that was never put to an engine.
            try:
                unranged = await self.search(query, language=language, time_range="", news=news, max_results=max_results,
                                             keep_profiles=keep_profiles, keep_hosts=keep_hosts, page=page)
            except _EnginesDown:
                raise                     # the engines the range had left out did not answer either
            except ApiUnavailable:
                pass                      # a failed second try is not an outage: what the first call said stands
            else:
                if applied is not None:
                    applied["time_range"] = ""
                return unranged
        if not results and silent and await self._mostly_silent(silent, news):
            raise _EnginesDown(f"SearXNG found nothing and {len(silent)} of its engines did not answer")
        return results

    async def _ask(self, query: str, news: bool, params: dict[str, str]) -> tuple[dict[str, Any], set[str]]:
        """SearXNG's answer, and the engines it says did not respond. Those that found something are noted."""
        try:
            data = await self._api.get_json(f"{self.base}/search", {
                "q": query, "format": "json", "safesearch": "0", "categories": "news" if news else "general", **params})
        except ApiUnavailable as exc:
            if exc.status == 403:
                raise ApiUnavailable(
                    "SearXNG refused format=json (HTTP 403): add `json` under `search.formats` in its "
                    "settings.yml — backend/searxng/settings.yml already does.", status=403) from exc
            raise
        if not isinstance(data, dict):
            raise ApiUnavailable("SearXNG answered with something that is not a result object")
        with expected_shape("SearXNG"):
            found = [row for row in (*(data.get("results") or []), *(data.get("infoboxes") or [])) if isinstance(row, dict)]
            self._answering[news].update(engine for row in found for engine in _engines_of(row))
            silent = {str(entry[0]): str(entry[1]) for entry in data.get("unresponsive_engines") or []
                      if isinstance(entry, (list, tuple)) and len(entry) >= 2}
        self.unresponsive.update(silent)
        return data, set(silent)

    async def _mostly_silent(self, silent: set[str], news: bool) -> bool:
        """Whether an answer with nothing in it says nothing about the question, because most engines were ``silent``.
        SearXNG names one it has suspended on every answer, for hours, so one of several is no outage. Which engines work
        is known by what they found, and before calling it an outage by one question that has an answer everywhere."""
        def mostly() -> bool:
            return len(silent) > len(self._answering[news] - silent)

        async with self._checking:
            if mostly():
                await self._ask(_EVERY_ENGINE_KNOWS, news, {})
        return mostly()

    def _parse(self, data: dict[str, Any], max_results: int, keep_profiles: bool = False,
               keep_hosts: frozenset[str] = frozenset()) -> list[WebResult]:
        results: list[WebResult] = []
        seen: set[str] = set()
        for raw in data.get("results") or []:
            if not isinstance(raw, dict):
                continue                        # one malformed row must not cost the whole query
            url = _strip_tracking(str(raw.get("url") or ""))
            if not url.startswith(("http://", "https://")) or url in seen:
                continue
            domain = registrable_domain(url)
            if domain in DENY_HOSTS and not (keep_profiles and domain == PROFILE_HOST) and domain not in keep_hosts:
                continue                        # the gateway would refuse it; a wasted lead. The exceptions are
                                                # a caller that READS a profile result's title and never fetches it
                                                # (research.profile_from_hits, docs/adr/0012), and a study that
                                                # reads one platform's results as links (keep_hosts: a Reddit
                                                # post, a LinkedIn company page) — the gateway refuses them still
            seen.add(url)
            published = str(raw.get("publishedDate") or raw.get("pubdate") or "")[:10]
            results.append(WebResult(url=url, title=str(raw.get("title") or "").strip(),
                                     snippet=str(raw.get("content") or "").strip(),
                                     engines=tuple(sorted(_engines_of(raw))), published=published))
            if len(results) >= max_results:
                break
        return results


# (query, results, person_scoped, meta) — see RunSearch.on_search
SearchSink = Callable[[str, list[WebResult], bool, dict[str, Any]], None]


@dataclass
class RunSearch:
    """One run's view of the shared search service: a hard query cap, a cache so the same
    question is never asked twice, and a circuit breaker that lets one query through again after a minute. Never raises — an unavailable search
    tier simply yields nothing and the caller moves down the ladder.

    ``on_search`` is the provenance seam (plan workstream D): told once per query the tier ANSWERED —
    ``(query, results, person_scoped, {"news", "time_range", "engines"})``, falsy entries left out — and
    with ``{"capped": True}`` and no results for "nothing more was searched": ONCE per run with the query
    ``""`` when the queries that spent the last slot have come back (the marker every capped run writes:
    every production caller asks ``available`` first, so once the cap is spent no later query reaches
    this seam — review B3 I-1), and once per distinct query that still reaches it after (searches
    gathered across the last slot), with the ``seam`` its caller named. A cache hit asks nothing new and
    tells nothing; a query that failed has no answer to tell."""

    backend: WebSearch
    cap: int = 60
    used: int = 0
    failures: int = 0
    last_error: str = ""
    on_search: SearchSink | None = None
    clock: Callable[[], float] = time.monotonic
    _consecutive: int = 0
    _outages: int = 0                   # failures that counted: queries in flight together go down in one outage
    _opened_at: float | None = None     # when the circuit last opened
    _probing: bool = False              # the one query asked of an open circuit is on its way
    _asking: int = 0                    # queries sent and not yet come back
    _cache: dict[tuple[str, str, str, bool, bool, frozenset[str], int], list[WebResult]] = field(default_factory=dict)
    _capped_told: set[str] = field(default_factory=set)
    _cap_marked: bool = False
    _budget_spent: bool = False         # the backend's own per-run request allowance ran out (ApiBudgetSpent)

    @property
    def available(self) -> bool:
        if self.capped:
            return False
        if self._consecutive < _CIRCUIT_OPENS_AFTER:
            return True
        return (not self._probing and self._opened_at is not None
                and self.clock() - self._opened_at >= _CIRCUIT_PROBE_AFTER_S)

    @property
    def capped(self) -> bool:
        """This run has asked every free question it may. Not the same as a broken tier: the tier
        answered — the answer for the rest of the run is "nothing more", and nothing is bought instead
        (founder decision 2026-09-24, spec 2026-09-24 §1). A broken tier (the circuit breaker open) is
        ``not available`` without being capped, and ADR-0010 still lets that fall back. The backend's own
        request allowance (``apiclient`` RT-06) running out first is the same cap reached by another count:
        a query asked again without its time range is two requests, so 200 such queries spend 400."""
        return self.used >= self.cap or self._budget_spent

    def refused_by_cap(self, query: str) -> bool:
        """Whether ``query`` reached this run after its cap was spent, and so was never asked — for the caller that
        gathered it to count what the cap left unasked (REVISION 6), beside the row ``on_search`` was told. Keyed on
        the query's words, as that row is: the same words asked with other options share the answer."""
        return " ".join(query.split()) in self._capped_told

    async def search(self, query: str, *, language: str = "", time_range: TimeRange = "",
                     news: bool = False, max_results: int = 10, keep_profiles: bool = False,
                     keep_hosts: frozenset[str] = frozenset(), person_scoped: bool = False,
                     seam: str = "", page: int = 1) -> list[WebResult]:
        results, _ok = await self.search_ok(query, language=language, time_range=time_range, news=news,
                                            max_results=max_results, keep_profiles=keep_profiles,
                                            keep_hosts=keep_hosts, person_scoped=person_scoped, seam=seam, page=page)
        return results

    async def search_ok(self, query: str, *, language: str = "", time_range: TimeRange = "",
                        news: bool = False, max_results: int = 10, keep_profiles: bool = False,
                        keep_hosts: frozenset[str] = frozenset(), person_scoped: bool = False, seam: str = "",
                        on_refused: Callable[[], None] | None = None, page: int = 1) -> tuple[list[WebResult], bool]:
        """``search``, plus whether THIS query was answered. ``False`` only when this query's own call
        failed, or it was skipped because the circuit is open. Six companies share one RunSearch, so a
        caller that compared the run-wide failure counter before and after its own awaits would count
        another company's timeout as its own — and buy metered search for a clean "nothing found".
        A query refused because the run's cap is spent is answered: the answer is "nothing more"
        (:meth:`refused_by_cap` tells the two apart by the query's words; ``on_refused`` is called when
        THIS call was so refused — for a caller that asks the same words twice with other options, where
        the words cannot say which of the two was asked: review B4-2 M-2).

        ``keep_hosts``: registrable domains of the deny-list whose results THIS query keeps, for a study that reads a
        platform's search results as links and never fetches them (a Reddit post, a LinkedIn company page — B5). The
        gateway still refuses every one of them; the study that asked keeps only the pages it reads
        (``context.keeping``).

        ``person_scoped``: the query is about a person (a corroboration search), so what the record keeps
        of it is its results' addresses only (ledger Rulings 7 and 33). ``seam``: the stage asking, said on
        the row of a query the spent cap refused — as the callers' own rows of what they did not ask say it."""
        query = " ".join(query.split())
        key = (query, language, time_range, news, keep_profiles, keep_hosts, page)
        if key in self._cache:
            return self._cache[key][:max_results], True
        if not query:
            return [], True
        if not self.available:
            if self.capped:
                self._refused(query, person_scoped, seam, on_refused)
            return [], self.capped
        self.used += 1
        self._asking += 1
        probe = self._consecutive >= _CIRCUIT_OPENS_AFTER
        self._probing = self._probing or probe
        sent_after = self._outages
        applied = {"time_range": time_range}     # a backend asks again without a range nothing answered (Searxng.search)
        try:
            # a backend that sends a query to a further third party says so, and is told which queries name a person
            scope = {"person_scoped": person_scoped} if getattr(self.backend, "accepts_person_scope", False) else {}
            # ``page`` is sent only beyond the first, so a backend that predates it is asked exactly what it always was;
            # ``applied`` likewise only with a range, the one thing a backend may drop. The backend is asked for at least
            # ten (the cache serves the next caller); only ``max_results`` are kept below
            results = await self.backend.search(query, language=language, time_range=time_range,
                                                news=news, max_results=max(max_results, 10),
                                                keep_profiles=keep_profiles, keep_hosts=keep_hosts, **scope,
                                                **({"page": page} if page > 1 else {}),
                                                **({"applied": applied} if time_range else {}))
        except ApiBudgetSpent:
            # the backend's per-run allowance of requests, not the tier, ran out: nothing was sent, so the slot is given
            # back and the query is refused as one past the cap is. Counted as a failure it opened the circuit, and a
            # broken tier lets per-company work buy the client's metered search — which a spent free cap must not
            self.used -= 1
            self._budget_spent = True
            self._refused(query, person_scoped, seam, on_refused)
            return [], True
        except Exception as exc:    # "never raises" is the contract: any backend fault is a failed query
            self.failures += 1
            if sent_after == self._outages:     # not a query that was already on its way when the last one failed
                self._outages += 1
                self._consecutive += 1
                if self._consecutive >= _CIRCUIT_OPENS_AFTER:
                    self._opened_at = self.clock()
            # an ApiUnavailable message is ours (host, status); any other message could carry the
            # query — which, for a corroboration search, is a person's name — so only its type is kept
            self.last_error = str(exc) if isinstance(exc, ApiUnavailable) else type(exc).__name__
            log.warning("free search failed (%s in a row; the circuit opens at %s): %s",
                        self._consecutive, _CIRCUIT_OPENS_AFTER, self.last_error)
            return [], False
        else:
            self._consecutive = 0
            self._cache[key] = results
            engines = sorted({engine for result in results for engine in result.engines})
            self._tell(query, results, person_scoped, {k: v for k, v in (
                ("news", news), ("time_range", applied["time_range"]), ("engines", engines)) if v})
            return results[:max_results], True
        finally:
            if probe:
                self._probing = False
            self._asking -= 1
            self._mark_cap_spent()

    def _refused(self, query: str, person_scoped: bool, seam: str, on_refused: Callable[[], None] | None) -> None:
        """A query the spent cap refused: its row told once per distinct query, and its caller told (``on_refused``)."""
        if query not in self._capped_told:
            self._capped_told.add(query)
            self._tell(query, [], person_scoped, {"capped": True, **({"seam": seam} if seam else {})})
        if on_refused is not None:
            on_refused()

    def _mark_cap_spent(self) -> None:
        """The run's one "nothing more" marker, told once the cap is spent and the last query sent has come back —
        answered or failed, since a failed query spends its slot too — so it follows every row of what was asked."""
        if self.capped and not self._asking and not self._cap_marked:
            self._cap_marked = True
            self._tell("", [], False, {"capped": True})

    def _tell(self, query: str, results: list[WebResult], person_scoped: bool, meta: dict[str, Any]) -> None:
        """``on_search``, which records and never decides anything: its failure is logged by type and the search goes on
        (the "never raises" contract above)."""
        if self.on_search is None:
            return
        try:
            self.on_search(query, results, person_scoped, meta)
        except Exception as exc:
            log.warning("recording a free search failed with %s", type(exc).__name__)
