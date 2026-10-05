"""PixelRAG as an extra, optional source for the free search tier (``docs/adr/0014``).

`PixelRAG <https://github.com/StarTrail-org/PixelRAG>`_ retrieves over screenshots of Wikipedia pages
(8.28M of them) through ``POST /search``. Here it is used for exactly one thing: a text query returns
Wikipedia article addresses, which join the free search tier's results as **leads to fetch, never
facts** — each URL still goes through the gateway and each claim is still grounded on the fetched page.
Tile images are never requested, so no vision-model cost is added.

It is local-demo only and off unless the operator sets ``PHIUTO_PIXELRAG_URL``: the query leaves the
machine for a third party. For that reason it is also never sent a query about a person, nor a news
query — Wikipedia is not news, and a corroboration query carries a name and an employer.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote, urlparse

from .apiclient import ApiClient, expected_shape
from .websearch import TimeRange, WebResult, WebSearch

PIXELRAG_HOST = "api.pixelrag.ai"
_WIKIPEDIA_SUFFIX = ".wikipedia.org"


def _article(raw: str) -> tuple[str, str] | None:
    """``(url, title)`` of a hit that is an https Wikipedia article address; anything else — a bare title, another
    host, an address the index should not hold — is dropped: what a third party answers is not trusted to name a
    host."""
    parsed = urlparse(raw.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host.endswith(_WIKIPEDIA_SUFFIX) or not parsed.path.startswith("/wiki/"):
        return None
    title = unquote(parsed.path[len("/wiki/"):]).replace("_", " ").strip()
    return (f"https://{host}{parsed.path}", title) if title else None


class PixelRag:
    name = "pixelrag"

    def __init__(self, base_url: str, *, user_agent: str, min_interval_s: float = 1.0,
                 timeout_s: float = 15.0, transport: object | None = None) -> None:
        self.base = base_url.rstrip("/")
        host = (urlparse(self.base).hostname or "").lower()
        if not host:
            raise ValueError(f"PHIUTO_PIXELRAG_URL is not a URL: {base_url!r}")
        self._api = ApiClient({host}, user_agent=user_agent, min_interval_s=min_interval_s,
                              timeout_s=timeout_s, transport=transport)  # type: ignore[arg-type]

    async def aclose(self) -> None:
        await self._api.aclose()

    async def search(self, query: str, *, max_results: int = 10) -> list[WebResult]:
        body = {"queries": [{"text": query}], "n_docs": max(1, min(max_results, 10)),
                "articles_only": True, "include_images": False}
        data = await self._api.post_json(f"{self.base}/search", body)
        with expected_shape("PixelRAG"):
            return self._parse(data, max_results)

    @staticmethod
    def _parse(data: Any, max_results: int) -> list[WebResult]:
        results: list[WebResult] = []
        seen: set[str] = set()
        for hit in data["results"][0]["hits"]:
            article = _article(str(hit.get("url") or "")) if isinstance(hit, dict) else None
            if article is None or article[0] in seen:
                continue                      # one malformed or repeated row (an article has many tiles) costs nothing
            seen.add(article[0])
            results.append(WebResult(url=article[0], title=article[1], engines=("pixelrag",)))
            if len(results) >= max_results:
                break
        return results


class WithPixelRag:
    """The free search backend (SearXNG) with PixelRAG's Wikipedia leads appended after its own results.

    PixelRAG failing never costs the query: SearXNG's answer stands, and SearXNG failing still raises, so the
    run's circuit breaker sees the tier that matters."""

    name = "searxng"
    accepts_person_scope = True            # RunSearch passes ``person_scoped`` to a backend that says so

    def __init__(self, primary: WebSearch, extra: PixelRag) -> None:
        self.primary = primary
        self.extra = extra

    @property
    def unresponsive(self) -> dict[str, str]:
        return getattr(self.primary, "unresponsive", {})

    async def aclose(self) -> None:
        await self.primary.aclose()
        await self.extra.aclose()

    async def search(self, query: str, *, language: str = "", time_range: TimeRange = "", news: bool = False,
                     max_results: int = 10, keep_profiles: bool = False, keep_hosts: frozenset[str] = frozenset(),
                     person_scoped: bool = False) -> list[WebResult]:
        results = await self.primary.search(query, language=language, time_range=time_range, news=news,
                                            max_results=max_results, keep_profiles=keep_profiles,
                                            keep_hosts=keep_hosts)
        if person_scoped or news or time_range:
            return results
        try:
            more = await self.extra.search(query, max_results=max_results)
        except Exception:                     # a best-effort extra; its message could carry the query, so none is kept
            return results
        known = {r.url for r in results}
        return results + [r for r in more if r.url not in known]
