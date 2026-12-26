"""``people.broker`` — a licensed people-data provider as a lead source for the person rung (``docs/adr/0013``).

The person rung reads what the employer published: team, management and contact pages, then a bounded exploration
of the site and dated press (``people.py``). When all of that names nobody, the next-cheapest source is a provider
that already holds the answer — a metered lookup that returns name, title and, where it has one, a verified work
address, for a few cents a hit — and, with some providers, something for a miss too. This module is the seam for such a provider and nothing more:
one protocol the pipeline depends on (:class:`PeopleSearch`), and the per-run guard around it (:class:`RunPeople`).
No provider is named here, and none is configured by default — with no adapter wired, the rung behaves exactly as it
did before.

What a provider says is **a lead, never a fact** — the rule every free and metered source here keeps. It is held to
gates in code (``people.find_via_broker``) and it is recorded and shown as what it is: provider-reported, not read
from a page.

Failure is an expected state, as in ``websearch``: a provider rate-limits, a key lapses. A failed lookup returns
nothing, three in a row open the circuit for the rest of the run, and the caller falls through to the exploration.

A leaf that imports nothing of the package: ``sources`` holds it, and ``context`` imports ``sources``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

log = logging.getLogger("phiuto.peoplesearch")

_CIRCUIT_OPENS_AFTER = 3
DEFAULT_CAP = 25            # lookups one run may make — each is metered, so the run's own ceiling is not the only bound


@dataclass(frozen=True)
class PersonHit:
    """One person as the provider reported them. Every field is the provider's word — none is verified here."""

    name: str
    title: str
    profile_url: str = ""       # the person's own public profile, if the provider has one: a link for the seller
    email: str = ""             # a work address the provider reports; see ``email_verified``
    email_verified: bool = False    # the provider says it deliverability-checked the address
    # Deliberately no phone field: a number is never kept (``identity/01``), so an adapter has nowhere to put one.


@dataclass(frozen=True)
class Answer:
    """One lookup's outcome. ``answered`` is False only when the lookup was not made or failed — an empty ``hits``
    with ``answered`` True is the provider's own "nobody", which the caller does not retry. ``billed_eur`` is what THIS
    call cost: nothing for a cache hit, so a company asked about twice is paid for once; None for a failed lookup that
    may have been billed with no figure said, which the caller books at what it held for it."""

    hits: list[PersonHit]
    answered: bool
    billed_eur: float | None = 0.0


@dataclass(frozen=True)
class Found:
    """What a lookup returned. ``charged_eur`` is the provider's own statement of what THIS call cost, when it makes
    one (a metered service reports its charge); ``None`` means the operator's price per hit is applied instead."""

    hits: list[PersonHit]
    charged_eur: float | None = None


class PeopleSearch(Protocol):
    """What the pipeline depends on. A provider's adapter is one implementation; a test fake is another. ``find`` returns
    the people, or a :class:`Found` where the provider states its charge."""

    name: str       # said to the seller, and on the cost line: what the provider is called
    host: str       # the registrable domain the provider answers from — the origin the evidence is filed under

    async def find(self, company: str, domain: str, titles: list[str], *, country: str = "",
                   limit: int = 5) -> list[PersonHit] | Found: ...

    async def aclose(self) -> None: ...


@dataclass
class RunPeople:
    """One run's view of the people-data provider: a hard cap on lookups, a cache so the same company is never asked
    twice, and a circuit breaker. Never raises — an unavailable provider simply yields nothing.

    ``eur_per_hit`` is what the operator's contract says one returned person costs; the caller books each answer's
    ``billed_eur`` on the run's meter, so the run's ceiling bounds this spend too — a miss included, which a provider may
    bill, and a lookup that failed after it may have been served; the operator's price per hit is only the fallback when
    an answered lookup states no charge. The ceiling on a run is then ``cap`` lookups at whatever the provider's own
    per-call limit allows; ADR-0013 states it."""

    backend: PeopleSearch
    eur_per_hit: float          # required: a paid adapter that forgot its price would be invisible to the meter
    cap: int = DEFAULT_CAP
    used: int = 0
    hits: int = 0
    failures: int = 0
    last_error: str = ""
    _consecutive: int = 0
    _cache: dict[tuple[str, tuple[str, ...]], list[PersonHit]] = field(default_factory=dict)

    @property
    def available(self) -> bool:
        return self._consecutive < _CIRCUIT_OPENS_AFTER and self.used < self.cap

    async def find(self, company: str, domain: str, titles: list[str], *, country: str = "",
                   limit: int = 5) -> Answer:
        key = (domain, tuple(t.casefold() for t in titles))
        if key in self._cache:
            return Answer(self._cache[key][:limit], True)
        if not domain or not self.available:
            return Answer([], False)
        self.used += 1
        try:
            found = await self.backend.find(company, domain, titles, country=country, limit=limit)
        except Exception as exc:    # "never raises" is the contract: any provider fault is a failed lookup
            self.failures += 1
            self._consecutive += 1
            # the exception's TYPE only: its message can quote the company, or a person the provider named
            self.last_error = type(exc).__name__
            log.warning("people lookup failed (%s of %s before the circuit opens): %s",
                        self._consecutive, _CIRCUIT_OPENS_AFTER, self.last_error)
            billed = getattr(exc, "charged_eur", None)         # what the adapter still read of a charge (treg.py)
            if billed is None and not getattr(exc, "served", False):
                billed = 0.0                                    # never sent, or refused
            return Answer([], False, None if billed is None else round(max(0.0, billed), 5))
        self._consecutive = 0
        charged = found.charged_eur if isinstance(found, Found) else None
        hits = list(found.hits if isinstance(found, Found) else found)[:limit]
        self._cache[key] = hits
        self.hits += len(hits)
        billed = charged if charged is not None else len(hits) * self.eur_per_hit
        return Answer(hits, True, round(max(0.0, billed), 5))

    async def aclose(self) -> None:
        await self.backend.aclose()
