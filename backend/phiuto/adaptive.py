"""What the search has learned so far — and what it does about it (docs/adr/0015).

Discovery used to be a script: one cheap model call wrote 6-9 queries up front and each wave asked the next three, whatever
the earlier ones had found. A query that surfaced twelve companies that all fit and one that surfaced nothing were asked
the same way and never again looked at. This module is the memory that lets the search change its mind, and it is
deliberately small — a ledger of yield per source, and four rules that read it:

* **Deepen** what pays. A query that produced candidates, some of which turned out to fit, gets its next page of results
  asked (at most :data:`MAX_PAGES`). Page two of a productive query is somewhere new; the seventh query of a plan nobody has
  read is a guess.
* **Stop asking what cannot pay.** List queries ask for directories to mine. When two list pages have been opened and read
  and mined nothing, the rest of that kind is skipped — each one costs a search slot and a fetch.
* **Follow what fit.** The companies that fit say, better than the seller's brief did, what the target looks like; one cheap
  call turns them into new queries (``Discovery.adapt``).
* **Fetch the likeliest list pages first**: Jev ranks the candidate pages of a wave, so the few the wave may mine are the
  ones most likely to be a list of companies (:func:`rank_list_pages`).

Everything here is bookkeeping and ordering. It never raises, it never widens a cap (a page is a slot of the run's own search
cap like any query), and it decides nothing about a company — fit is still the spine's verdict.

A leaf: it imports nothing of the pipeline but the search result type.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from .websearch import WebResult

log = logging.getLogger("phiuto.adaptive")

MAX_PAGES = 3                 # pages of one query: the first, and two more for a query that keeps paying
_MIN_ACCEPTED = 2             # candidates a query must have produced before it is worth a second page
_MIN_FIT_RATE = 0.25          # …and the share of its PROCESSED candidates that fit (a fit of one in four pays for a page)
_DEEPEN_PER_WAVE = 2
_DEAD_AFTER = 2               # list pages read with nothing mined from any of them, before the kind is dropped


@dataclass
class Stat:
    text: str = ""            # the query as it was written (the key is folded)
    kind: str = "companies"
    pages: int = 1            # the deepest page asked
    accepted: int = 0         # candidates this source produced, as discovery took them
    fit: int = 0              # …of those the spine took further
    miss: int = 0             # …and those it rejected on the company's own merits


@dataclass
class Ledger:
    """Yield per query. Keyed on the query's words, folded — the same words asked with another page share one row."""

    queries: dict[str, Stat] = field(default_factory=dict)
    list_pages: int = 0           # list pages, surfaced by list queries, that were fetched and read
    list_mined: int = 0           # companies those pages yielded

    @staticmethod
    def key(query: str) -> str:
        return " ".join(query.casefold().split())

    def asked(self, query: str, kind: str, page: int = 1) -> None:
        stat = self.queries.setdefault(self.key(query), Stat(text=query, kind=kind))
        stat.pages = max(stat.pages, page)

    def accepted(self, query: str, n: int) -> None:
        """``n`` candidates came of ``query`` directly."""
        stat = self.queries.get(self.key(query))
        if stat is not None and n > 0:
            stat.accepted += n

    def mined(self, query: str, n: int) -> None:
        """A list page ``query`` surfaced was fetched and read, and yielded ``n`` companies. This — not the asking — is what
        a list query is judged by: a query whose search failed, was refused by the cap, or whose pages the wave never got to
        has shown nothing about the kind."""
        stat = self.queries.get(self.key(query))
        if stat is None:
            return
        stat.accepted += max(0, n)
        if stat.kind == "list":
            self.list_pages += 1
            self.list_mined += max(0, n)

    def learn(self, query: str, fit: bool) -> None:
        """One of the query's candidates has been through the spine: it fit, or it did not."""
        stat = self.queries.get(self.key(query))
        if stat is not None:
            stat.fit += int(fit)
            stat.miss += int(not fit)

    def list_is_dead(self) -> bool:
        """Two list pages opened and read, and not one company mined from any of them: the rest of that kind would be the
        same spent slot and fetch again."""
        return self.list_pages >= _DEAD_AFTER and self.list_mined == 0

    def productive(self, stat: Stat) -> bool:
        processed = stat.fit + stat.miss
        return stat.accepted >= _MIN_ACCEPTED and stat.fit >= 1 and stat.fit / max(1, processed) >= _MIN_FIT_RATE

    def deepen(self, limit: int = _DEEPEN_PER_WAVE) -> list[tuple[str, str, int]]:
        """``(query, kind, next page)`` of the queries that earned another page, best fit rate first. Asking marks the page
        as asked, so one is never offered twice."""
        earned = [(key, stat) for key, stat in self.queries.items() if stat.pages < MAX_PAGES and self.productive(stat)]
        earned.sort(key=lambda item: (-item[1].fit / max(1, item[1].fit + item[1].miss), -item[1].fit))
        return [(stat.text or key, stat.kind, stat.pages + 1) for key, stat in earned[:limit]]

    def summary(self) -> dict[str, int]:
        return {"queries": len(self.queries), "productive": sum(self.productive(s) for s in self.queries.values()),
                "list_mined": self.list_mined}


_RANK_QUESTION = ("The search result in `results.{rid}` is a page that lists several companies — a member list, an exhibitor "
                  "list, an award list, a supplier directory — rather than an article about one company or a company's "
                  "own front page.")


async def rank_list_pages(jev: Any, results: list[WebResult], *, meter: Any = None) -> list[WebResult]:
    """``results`` ordered by how likely each is to be a list of companies, likeliest first — ties and a failed call leave the
    engine's own order. One request asks about every result (a Noul each; they are answered in parallel), on the result's
    title, address and snippet only: nothing is fetched to rank. Only ordering changes — a page ranked low is still mined if
    the wave has room, so a wrong judgement costs a position, never a page."""
    if jev is None or len(results) < 2:
        return results
    rows = {f"r{i}": {"title": r.title[:160], "url": r.url[:200], "snippet": r.snippet[:300]} for i, r in enumerate(results)}
    try:
        answers = await jev.evaluate_nouls({"results": rows}, {rid: _RANK_QUESTION.format(rid=rid) for rid in rows},
                                           meter=meter)
    except Exception as exc:
        log.warning("Jev list-page ranking failed (%s) — the engine's own order stands", type(exc).__name__)
        return results
    scored = sorted(range(len(results)), key=lambda i: -answers.get(f"r{i}", 0.5))      # stable: ties keep their order
    return [results[i] for i in scored]
