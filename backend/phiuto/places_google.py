"""A check on Google Maps for ONE lead the seller is looking at (docs/adr/0022): Google is never a source of leads.

Why it is this narrow. A Google Cloud account billed in the EEA is under Google's EEA terms: of what the Places API
returns, only the place ID (and, for 30 days, the coordinates) may be kept, and the rest may be used only for the listed
"Permitted Uses". This relies on use no. 3 — "enable Customers to visualize and manage Places content related to a sales
team's customers or opportunities" — which is our reading, not Google's confirmation. So:

* A person presses a button on one lead. No run, schedule or model calls this.
* What is kept is the place ID, dates and request counts (``tables.py``: ``place_links``, ``place_usage``). The name,
  the business status, the link to the listing and the third-party attributions go back to whoever asked and are
  forgotten: never written, logged, cached, exported or shown to a model.
* What is sent is a company's name and town, and its country as a region code. A name that reads as a person's, or holds
  a contact detail or a personal identity number, is not sent at all.
* Every request's field mask is a row of :data:`MASKS` — the mask decides the price — and its place under the caps is
  taken in one transaction BEFORE it is sent. No retries. A 403 or 429 stops the feature until the process restarts.

Prices and free allowances are as they were read in December 2026 and have not been verified since; no request has ever
been made against the live service (there was no key).
"""

from __future__ import annotations

import logging
import re
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from types import MappingProxyType
from typing import Any

import httpx

from . import memory, namesafe
from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .config import Settings
from .geo import ISO, REGIONS
from .models import now_iso
from .redact import PERSONNUMMER_MASK, find_personnummer
from .store import Store
from .tables import Scrub
from .urls import isolated_site, registrable_domain

log = logging.getLogger("phiuto.places_google")

HOST = "places.googleapis.com"
SEARCH_URL = f"https://{HOST}/v1/places:searchText"
PLACE_URL = f"https://{HOST}/v1/places/"                 # + the place ID

LINK_MASK = "places.id"
DETAILS_MASK = "id,displayName,businessStatus,googleMapsUri,attributions"


@dataclass(frozen=True)
class Sku:
    name: str           # as Google's price list names it
    counter: str        # its counter in ``place_usage``; one named in MONTHLY_CAPS draws on the month's allowance


# The only requests this module can make. A mask decides what Google charges, so one that is not a row here is refused
# before anything is sent: a field added to a mask cannot move a request to a dearer price unnoticed.
MASKS: Mapping[str, Sku] = MappingProxyType({
    LINK_MASK: Sku("Text Search Essentials (IDs Only)", "ids"),          # not charged, as read
    DETAILS_MASK: Sku("Place Details Pro", "pro"),
})
# The month's counters and the setting that caps each. A request of another billed class needs its row here.
MONTHLY_CAPS: Mapping[str, str] = MappingProxyType({"pro": "google_maps_monthly_pro"})

LINK_DAYS = 365          # ``tables.py``'s keep_days for ``place_links``: an ID this old is looked up afresh
_KEY_SHAPE = re.compile(r"[!-~]{1,200}")                 # printable ASCII: anything else cannot be a header
_PLACE_ID = re.compile(r"[A-Za-z0-9_-]{1,512}")          # it goes into a URL's path, so nothing that could leave it
_TOWN = re.compile(r"[^\W\d_][^\d@/\\<>]{0,59}")
_NAME_CHARS = 120
_CODES = frozenset(ISO.values())
_LANGUAGE = {"SE": "sv", "NO": "no", "DK": "da", "FI": "fi", "IS": "is", "DE": "de", "AT": "de", "CH": "de",
             "NL": "nl", "BE": "nl", "FR": "fr", "ES": "es", "PT": "pt", "IT": "it", "PL": "pl", "CZ": "cs",
             "EE": "et", "LV": "lv", "LT": "lt", "GB": "en", "IE": "en", "US": "en", "CA": "en", "AU": "en"}

# Shown by ``doctor`` while the check is asked for and not accepted, and printed in backend/README.md.
OPERATOR_NOTICE = (
    "Before the Google Maps check is switched on: "
    "(1) Sent to Google (places.googleapis.com), only when you press the button on one lead: a company's name and town, "
    "and its country as a region code. Never a person, an e-mail address, your name or your brief. "
    "(2) Kept: Google's place ID for the company, two dates and request counts. Nothing else Google returns is stored, "
    "logged, exported or given to a model. "
    "(3) A Google Cloud account billed in the EEA (Sweden is) is under Google's EEA terms, which allow Places content only "
    "for listed Permitted Uses. This feature relies on no. 3, 'enable Customers to visualize and manage Places content "
    "related to a sales team's customers or opportunities'. That is OUR reading; Google has not confirmed it. You switch it "
    "on under your own Google account and terms. "
    "(4) Google is deliberately not used to find companies: those terms do not allow it. "
    "(5) You need your own billing account and key. Prices and free allowances are Google's and can change, and the caps "
    "here count only this program's requests: restrict the key to Places API (New) and set a daily quota in the console. "
    "(6) Your own terms must say that the application includes Google Maps features and content, whose use is subject to "
    "the Google Maps End User Additional Terms of Service (https://maps.google.com/help/terms_maps/) and the Google "
    "Privacy Policy (https://policies.google.com/privacy). "
    "(7) Do not copy what the panel shows into a CRM, by hand or in bulk. "
    "To accept: PHIUTO_GOOGLE_MAPS_TERMS_ACK=1.")

# Why this process asks Google nothing more; "" while it may. Module-level on purpose: a refused key or a spent quota
# holds for every run and every request, and only the operator can put it right.
_stopped = ""


class Refused(Exception):
    """Why there is no answer. ``message`` is for the person who pressed the button and quotes nothing Google sent."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Gone(Refused):
    """Google no longer knows a stored place ID."""

    def __init__(self) -> None:
        super().__init__(409, "maps_gone", "Google no longer knows that place. The link was removed; check again to look "
                                           "for it anew.")


@dataclass(frozen=True, repr=False)          # no repr: what Google said must not reach a log line by accident
class Listing:
    """What Google said, for one answer. Never stored: its only way out is the response to the person who asked."""

    name: str
    business_status: str
    maps_uri: str
    attributions: tuple[tuple[str, str], ...]         # (provider, providerUri)


def key_usable(settings: Settings) -> bool:
    return bool(_KEY_SHAPE.fullmatch(settings.google_maps_api_key))


def enabled(settings: Settings, *, internet_facing: bool) -> bool:
    """On only with the key, the check AND the acknowledgement, on a server for this machine alone. Offline mode promises
    no network and its companies are invented, so it is off there too."""
    return bool(key_usable(settings) and settings.google_maps_check and settings.google_maps_ack
                and not settings.offline and not internet_facing)


def company_key(company: Mapping[str, Any]) -> str:
    """The company's site, a tenant's own name on a shared platform included; "" for a company with none."""
    return isolated_site(str(company.get("domain") or company.get("website") or ""))


def _plain(value: Any) -> str:
    return " ".join(namesafe.clean(str(value or "")).split())


def _region(country: str) -> str:
    """The two-letter code of ONE country ("Sweden", "SE"), or "" — never a region's first country."""
    text = country.strip().casefold()
    if text in REGIONS:
        return ""
    if len(text) == 2 and text.upper() in _CODES:
        return text.upper()
    return ISO.get(text, "")


def _locale(company: Mapping[str, Any]) -> dict[str, str]:
    region = _region(str(company.get("register_country") or company.get("country") or ""))
    language = _LANGUAGE.get(region, "")
    return {**({"regionCode": region} if region else {}), **({"languageCode": language} if language else {})}


def query_of(company: Mapping[str, Any]) -> dict[str, Any]:
    """The Text Search body, and the whole of what leaves about a lead: the company's name and town, and its country as
    a region code. Raises :class:`Refused` for a company that must not be sent — before anything is counted."""
    name = _plain(company.get("name"))[:_NAME_CHARS].strip()
    orgnr = str(company.get("orgnr") or "")
    if not name or not company_key(company):
        raise Refused(409, "maps_not_sent", "Not sent to Google: this lead has no company name and website to look up.")
    # a sole trader is named after, and numbered as, a person: neither is sent
    if (namesafe.looks_personal(name, str(company.get("domain") or "")) or namesafe.has_name(name)
            or namesafe.has_contact(name) or find_personnummer(name) or find_personnummer(orgnr)
            or PERSONNUMMER_MASK in name + orgnr):
        raise Refused(409, "maps_not_sent", "Not sent to Google: this company's name or number reads as a person's, or "
                                            "holds a contact detail.")
    town = _plain(company.get("city"))
    if not _TOWN.fullmatch(town) or namesafe.looks_personal(town) or namesafe.has_contact(town):
        town = ""
    return {"textQuery": f"{name} {town}".strip(), **_locale(company), "includePureServiceAreaBusinesses": True,
            "pageSize": 1}


# ── the caps ─────────────────────────────────────────────────────────────────


def reserve(store: Store, settings: Settings, run_id: str, mask: str, *, then: str = "") -> None:
    """Take one request's place under the run's cap and the month's, in one transaction and BEFORE it is sent: two
    presses at once cannot both take the last one, and a request that then fails has still been counted. ``then``: the
    request this one is made for (an ID is asked for to read the details): where the caps leave no room for that one,
    this one is not made either."""
    sku = MASKS.get(mask)
    if sku is None:
        raise Refused(500, "maps_unknown_request", "That request is not one Phiuto makes of Google. Nothing was sent.")
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    run_counter = f"run:{run_id}"
    with store.tx() as db:
        asked = db.execute("SELECT COALESCE(SUM(count),0) AS n FROM place_usage WHERE counter=?",
                           (run_counter,)).fetchone()["n"]
        needed = [sku, MASKS[then]] if then else [sku]
        if asked + len(needed) > settings.google_maps_per_run:
            raise Refused(429, "maps_cap", f"This run's cap of {settings.google_maps_per_run} requests to Google Maps "
                                           "(PHIUTO_GOOGLE_MAPS_PER_RUN) allows no further check.")
        for billed in needed:
            if not (cap_setting := MONTHLY_CAPS.get(billed.counter)):
                continue
            row = db.execute("SELECT count FROM place_usage WHERE month=? AND counter=?", (month, billed.counter)).fetchone()
            cap = getattr(settings, cap_setting)
            if (row["count"] if row else 0) >= cap:
                raise Refused(429, "maps_cap", f"This month's cap of {cap} {billed.name} requests is reached.")
        for counter in (sku.counter, run_counter):
            db.execute("INSERT INTO place_usage(month,counter,count) VALUES(?,?,1) "
                       "ON CONFLICT(month,counter) DO UPDATE SET count=count+1", (month, counter))


# ── the client ───────────────────────────────────────────────────────────────


class Places:
    """One press of the button: the Places API (New), pinned to its host, the key in a header and never in a URL. The
    caller closes it."""

    def __init__(self, store: Store, settings: Settings, run_id: str, *,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.store, self.settings, self.run_id = store, settings, run_id
        self.api = ApiClient({HOST}, user_agent=settings.user_agent, min_interval_s=0.1, timeout_s=10.0,
                             transport=transport)

    async def aclose(self) -> None:
        await self.api.aclose()

    async def _ask(self, mask: str, *, body: dict[str, Any] | None = None, place_id: str = "",
                   params: dict[str, str] | None = None, then: str = "") -> Any:
        global _stopped
        if _stopped:
            raise Refused(503, "maps_stopped", _stopped)
        reserve(self.store, self.settings, self.run_id, mask, then=then)
        headers = {"X-Goog-Api-Key": self.settings.google_maps_api_key, "X-Goog-FieldMask": mask}
        try:
            with expected_shape(HOST):
                if body is not None:
                    return await self.api.post_json(SEARCH_URL, body, headers=headers)
                return await self.api.get_json(PLACE_URL + place_id, params, headers=headers)
        except ApiUnavailable as exc:
            log.warning("Google Maps request failed (HTTP %s)", exc.status or "none")     # never its URL or body
            if exc.status in (403, 429):
                why = ("refused the key (HTTP 403): check the key, its restrictions and billing" if exc.status == 403
                       else "said the quota is spent (HTTP 429)")
                _stopped = (f"The Google Maps check is stopped until Phiuto is restarted: Google {why}. Nothing was "
                            "retried.")
                raise Refused(503, "maps_stopped", _stopped) from None
            if exc.status == 404 and place_id:
                raise Gone() from None
            raise Refused(502, "maps_unavailable", "Google Maps did not answer. Nothing was retried.") from None

    async def link(self, company: Mapping[str, Any]) -> str:
        """The place ID Google's first hit for the company has, or "" for none. Only the ID is asked for, so the match
        is unverified: nothing comes back that would say whose place it is."""
        answer = await self._ask(LINK_MASK, body=query_of(company), then=DETAILS_MASK)
        try:
            with expected_shape(HOST):
                places = answer.get("places") or []
                found = places[0]["id"] if places else ""
        except ApiUnavailable:
            raise Refused(502, "maps_unavailable", "Google Maps answered in a shape Phiuto does not know.") from None
        return found if isinstance(found, str) and _PLACE_ID.fullmatch(found) else ""      # a null is no ID, not "None"

    async def details(self, place_id: str, company: Mapping[str, Any]) -> Listing:
        """The live facts of one place, for the caller to show and forget."""
        answer = await self._ask(DETAILS_MASK, place_id=place_id, params=_locale(company))
        try:
            with expected_shape(HOST):
                return Listing(
                    name=str((answer.get("displayName") or {}).get("text") or ""),
                    business_status=str(answer.get("businessStatus") or ""),
                    maps_uri=_web_address(answer.get("googleMapsUri")),
                    attributions=tuple((str(a.get("provider") or ""), _web_address(a.get("providerUri")))
                                       for a in answer.get("attributions") or []))
        except ApiUnavailable:
            raise Refused(502, "maps_unavailable", "Google Maps answered in a shape Phiuto does not know.") from None


def _web_address(value: Any) -> str:
    """An address as Google gave it, or "" for anything a page must not link to."""
    return value if isinstance(value, str) and value.startswith(("https://", "http://")) else ""


# ── the link that is kept ────────────────────────────────────────────────────


def _linked(store: Store, key: str) -> str:
    """The stored place ID, or "". Every link older than LINK_DAYS is removed here first: the retention sweeper runs
    only on an internet-facing server, where this check is off."""
    oldest = (datetime.now(timezone.utc) - timedelta(days=LINK_DAYS)).isoformat(timespec="seconds")
    try:
        store.write("DELETE FROM place_links WHERE linked_at<?", (oldest,))
    except sqlite3.Error as exc:        # housekeeping never fails a check, and the read below still skips an old one
        log.warning("old place IDs could not be removed: %s", type(exc).__name__)
    row = store.row("SELECT place_id FROM place_links WHERE company=? AND linked_at>=?", (key, oldest))
    return row["place_id"] if row else ""


def unlink(store: Store, company: Mapping[str, Any]) -> bool:
    """Forget the company's place ID. True when there was one."""
    key = company_key(company)
    return bool(key) and store.write("DELETE FROM place_links WHERE company=?", (key,)) > 0


def erase(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """``place_links``'s erasure hook (``tables``): every link of a company on the erased person's domains goes. A sole
    trader's site is the person whether or not its address spells the name, and the row is only an ID that a later check
    looks up again, so there is nothing to keep by looking closer."""
    # ``domains`` are registrable domains: a platform's customer is under the platform's, as in ``memory.erase``
    gone = [(row["company"],) for row in db.execute("SELECT company FROM place_links").fetchall()
            if registrable_domain(row["company"]) in domains]
    db.executemany("DELETE FROM place_links WHERE company=?", gone)
    return len(gone)


async def check(store: Store, settings: Settings, *, run_id: str, company: Mapping[str, Any],
                transport: httpx.AsyncBaseTransport | None = None) -> Listing | None:
    """The press of the button: link the company to a place ID if it has none, then fetch that place's facts, live.
    ``None`` when Google names no place. The only things written are the ID, two dates and the run."""
    query_of(company)                       # a company that must not be sent is refused before anything else
    key = company_key(company)
    # a company that is somebody an erasure is about is looked up nowhere, and gets no new link
    if memory.is_erased_company(store, key, str(company.get("name") or "")):
        raise Refused(409, "maps_not_sent", "Not sent to Google: this lead has no company name and website to look up.")
    place_id = _linked(store, key)          # before the stop: old links are removed even when Google is asked nothing
    if _stopped:
        raise Refused(503, "maps_stopped", _stopped)
    places = Places(store, settings, run_id, transport=transport)
    try:
        if not place_id:
            place_id = await places.link(company)
            if not place_id:
                return None
            store.write("INSERT INTO place_links(company,place_id,run_id,linked_at) VALUES(?,?,?,?) "
                        "ON CONFLICT(company) DO UPDATE SET place_id=excluded.place_id, run_id=excluded.run_id, "
                        "linked_at=excluded.linked_at, checked_at=''", (key, place_id, run_id, now_iso()))
        try:
            listing = await places.details(place_id, company)
        except Gone:
            unlink(store, company)
            raise
        store.write("UPDATE place_links SET checked_at=? WHERE company=?", (now_iso(), key))
        return listing
    finally:
        await places.aclose()
