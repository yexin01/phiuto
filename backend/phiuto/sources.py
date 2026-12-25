"""The free tiers of the cost ladder (``docs/adr/0010``), as one run configures them.

Registers, the free web search, Sweden's job-ads API and the operator's rule for the client's paid search — built
once per run, closed with it. Everything that asks "may this run search for free, or must it buy?" asks it here, so
the ladder is decided in one place instead of being re-derived (and drifting) in ``research``, ``signals``,
``people`` and ``strategy``. Discovery keeps its own deficit rule (``discover.Discovery``), which is a different
question: how many candidates are still missing, not how one company is researched.

Moved out of ``discover`` on 2026-09-29; the old names there stay until 2026-10-13.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Literal

from .apiclient import ApiClient
from .config import Settings
from .filings_se import BULK_HOST as FILINGS_HOST, FilingsIndex, RunFilings
from .jobs import JOBTECH_HOST, JobAds
from .peoplesearch import RunPeople
from .pixelrag import PixelRag, WithPixelRag
from .places_osm import OsmPlaces, overpass_endpoint
from .places_overture import OverturePlaces
from .registers import REGISTER_HOSTS, Register, build_registers
from .registers_se import SwedenRegister
from .scb_api import SCB_HOST, ScbRegister
from .searchapis import KeyedSearch, Linkup, Mojeek
from .store import Store
from .treg import TREG_HOST, Treg
from .websearch import RunSearch, Searxng

log = logging.getLogger("phiuto.sources")

PaidSearch = Literal["fallback", "always", "never"]


@dataclass
class Sources:
    """The free tiers, as configured by the operator. Built once per run, closed with it."""

    registers: list[Register] = field(default_factory=list)
    web: RunSearch | None = None
    paid_search: PaidSearch = "fallback"
    jobs: JobAds | None = None          # Sweden's open job-ads API: hiring signals by organisation number
    filings: RunFilings | None = None   # Sweden's digitally filed annual reports: head-count and turnover by organisation number
    scb: ScbRegister | None = None      # SCB's business register (an operator's key): the employee-size class of a Swedish company
    people: RunPeople | None = None     # a licensed people-data provider (docs/adr/0013): None until an operator wires one
    keyed: KeyedSearch | None = None    # search providers with an operator's key (docs/adr/0026): paid, discovery only
    _clients: list[ApiClient | Searxng | Linkup | Mojeek] = field(default_factory=list)

    @property
    def paid_allowed(self) -> bool:
        return self.paid_search != "never"

    @property
    def free_search(self) -> RunSearch | None:
        """The free search tier *for per-company work* (signals, corroboration, exploration), or
        None. ``always`` means the metered search runs everywhere it did before the ladder, so
        those three keep their paid path; the free tiers then only add candidates."""
        if self.paid_search == "always" or self.web is None or not self.web.available:
            return None
        return self.web

    @property
    def web_capped(self) -> bool:
        """The free search tier is configured and this run has asked every question it may — not a broken tier. The
        discovery ladder's question: it searches the free tier under every ``paid_search`` rule, so its callers must
        see the cap under "always" too (review B4 M-2)."""
        return self.web is not None and self.web.capped

    @property
    def free_cap_spent(self) -> bool:
        """The run's free search tier is configured and has used its whole cap. From here on a company's research and
        exploration get what is free — and nothing is bought to make up for the cap (founder decision 2026-09-24). A
        BROKEN tier (its circuit open) is not spent: ADR-0010 still lets that fall back to the paid search. Under
        "always" per-company work never searches the free tier (:attr:`free_search`), so its cap is not theirs."""
        return self.paid_search != "always" and self.web_capped

    def company_search(self) -> tuple[RunSearch | None, bool]:
        """``(free, paid_ok)`` for ONE company's research: the free tier to search with (or None), and whether the
        client's paid search may be bought when there is none. The same answer for signals, people, exploration and
        the playbook: with a free tier, only that; with none, paid only if the operator allows it AND the free cap was
        not simply used up."""
        return self.free_search, self.paid_allowed and not self.free_cap_spent

    async def aclose(self) -> None:
        try:
            for client in self._clients:
                await client.aclose()
        finally:                    # the provider holds a key and sockets: closed even if another client's close raised
            if self.people is not None:
                await self.people.aclose()


def _make_people(s: Settings) -> RunPeople | None:
    """The people-data provider (docs/adr/0013), or None. Three things must all be true: the operator NAMED a provider, holds its
    token, and this run collects names at all — a public scout (``Settings.visitor``, ``people`` off) never reaches one."""
    if s.people_provider != "treg" or not s.treg_token or not s.people or s.visitor:
        if s.people_provider and s.people_provider != "treg":
            log.warning("PHIUTO_PEOPLE_PROVIDER=%r is not a provider this build has — no people lookup", s.people_provider)
        elif s.people_provider == "treg" and not s.treg_token:
            log.warning("PHIUTO_PEOPLE_PROVIDER=treg is set without TREG_TOKEN — no people lookup")
        return None
    api = ApiClient({TREG_HOST}, user_agent=s.user_agent, min_interval_s=0.2, timeout_s=70.0)   # treg polls a child up to 60 s
    return RunPeople(Treg(api, s.treg_token, max_cost_usd=s.treg_max_cost_usd), eur_per_hit=s.people_eur_per_hit,
                     cap=s.people_lookup_cap)


def _make_keyed(s: Settings) -> KeyedSearch | None:
    """The keyed search providers (docs/adr/0026), or None: each needs its key, both are paid, so "never" switches them
    off, and a public scout never has them (``hosting`` refuses the keys there at boot; this is the second lock)."""
    if s.paid_search == "never" or s.visitor:
        return None
    providers: list = []
    if s.linkup_api_key:
        providers.append((Linkup(s.linkup_api_key, user_agent=s.user_agent), s.linkup_eur_per_call))
    if s.mojeek_api_key:
        providers.append((Mojeek(s.mojeek_api_key, user_agent=s.user_agent), s.mojeek_eur_per_call))
    return KeyedSearch(providers, cap=s.search_query_cap) if providers else None


def make_sources(s: Settings, store: Store) -> Sources:
    paid: PaidSearch = s.paid_search if s.paid_search in ("fallback", "always", "never") else "fallback"  # type: ignore[assignment]
    if s.offline:
        return Sources(paid_search=paid)
    sources = Sources(paid_search=paid)
    if s.registers:
        api = ApiClient(REGISTER_HOSTS | {JOBTECH_HOST}, user_agent=s.open_data_user_agent, min_interval_s=1.0)
        # Sweden first (docs/adr/0012): its register is a local index of the free bulk file
        sources.registers = [SwedenRegister(s.registers_path), *build_registers(api, store)]
        sources.jobs = JobAds(api)
        sources._clients.append(api)
        if s.osm_places:
            try:
                _url, host = overpass_endpoint(s.osm_overpass_url)
            except ValueError as exc:       # never the public instance instead of the one the operator meant
                log.warning("OpenStreetMap places disabled: %s", exc)
            else:
                # its own client, pinned to that one host: the shared one's host list is the registers' and stays so.
                # Overpass asks for a pause between queries, a User-Agent that says who we are, and no parallel scripts
                osm = ApiClient({host}, user_agent=s.open_data_user_agent, min_interval_s=5.0, timeout_s=35.0,
                                max_calls=12, max_calls_per_host=12)
                sources.registers.append(OsmPlaces(osm, store, max_rows=s.osm_places_max, url=s.osm_overpass_url))
                sources._clients.append(osm)
        if s.overture_places:
            places = OverturePlaces(s.registers_path, max_rows=s.overture_places_max)
            if places.present:              # a local file the operator imported: no request, no client
                sources.registers.append(places)
            else:
                log.warning("PHIUTO_OVERTURE_PLACES is on but no index is imported (python -m phiuto.places_overture import)")
        if s.filings_se and s.filings_lookup_cap > 0:
            index = FilingsIndex(s.registers_path)
            if index.synced:            # no directory built: nothing to look up, and no request made
                reports = ApiClient({FILINGS_HOST}, user_agent=s.open_data_user_agent, min_interval_s=0.3, timeout_s=30.0,
                                    max_calls=2 * s.filings_lookup_cap + 8, max_calls_per_host=2 * s.filings_lookup_cap + 8)
                sources.filings = RunFilings(index, reports, cap=s.filings_lookup_cap)
                sources._clients.append(reports)
        if s.scb_api_key and s.scb_lookup_cap > 0:
            scb = ApiClient({SCB_HOST}, user_agent=s.open_data_user_agent, min_interval_s=0.25, timeout_s=20.0,
                            max_calls=s.scb_lookup_cap + 4, max_calls_per_host=s.scb_lookup_cap + 4)     # SCB: 5 requests a second
            sources.scb = ScbRegister(scb, s.scb_api_key, cap=s.scb_lookup_cap)
            sources._clients.append(scb)
    people = _make_people(s)
    if people is not None:
        sources.people = people
    keyed = _make_keyed(s)
    if keyed is not None:
        sources.keyed = keyed
        sources._clients.extend(backend for backend, _eur in keyed.providers)  # type: ignore[misc]
    if s.searxng_url:
        try:
            backend = Searxng(s.searxng_url, user_agent=s.user_agent)
        except ValueError as exc:
            log.warning("free search tier disabled: %s", exc)
        else:
            if s.pixelrag_url:
                try:
                    backend = WithPixelRag(backend, PixelRag(s.pixelrag_url, user_agent=s.user_agent))
                except ValueError as exc:
                    log.warning("PixelRAG leads disabled: %s", exc)
            sources.web = RunSearch(backend, cap=s.search_query_cap)
            sources._clients.append(backend)
    elif s.pixelrag_url:
        log.warning("PHIUTO_PIXELRAG_URL ignored: it adds to the free search tier, which needs PHIUTO_SEARXNG_URL "
                    "(alone it would switch off the paid fallback for a Wikipedia-only index)")
    return sources
