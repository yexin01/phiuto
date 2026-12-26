"""treg.to — the people-data provider behind ``peoplesearch.PeopleSearch`` (``docs/adr/0013``).

treg is a metered gateway to many data providers behind one token. Its routed ``treg.people.search`` endpoint takes
what we know about a company — its domain and the title we are looking for — tries its providers cheapest first within
a cost cap, and answers ``{output: {people: […]}, raw, _treg: {served_by, tried, charged_micro}}``. A miss on most providers
is free, but not on all: treg's catalog says "you pay the child that served AND every child tried before it that bills a miss
(14 of 23 do)", so a lookup that finds nobody can still cost — which is why the charge treg states is booked on every
answered lookup (``people.find_via_broker``) and each call carries a cost ceiling. The contract was read from treg's own published catalog on 2026-10-04 (``GET /catalog/endpoints/treg.people.search``,
``/llms.txt``); two things in it shape this adapter:

* **The rows are the providers' own and their shapes differ.** Names, titles and links are read under every spelling a
  provider is known to use, and a row that does not carry a name and a title is dropped, not guessed at. This mapping is
  checked against synthetic rows only — no live call has been made — so the first live run is its real test.
* **A title-only provider answers about the wrong company.** treg matches each provider on the variants of input it accepts,
  and when the company-scoped providers miss it falls through to some that take ``{title}`` alone (``wiza``, ``lusha``,
  cheap and with a high hit rate) — dropping our ``company_domain``. Their rows are people with that title anywhere. Those two
  are excluded from the route (``X-Treg-Route-Exclude``), and a row served by any provider that is not company-scoped (the five
  in :data:`_NOT_COMPANY_SCOPED`, a snapshot of the catalog's routing plan on 2026-10-04) is kept only if it itself states the
  company's domain.
* **A search row's email is not a verified address** (treg's own words: "a row's email is unconfirmed unless that row's
  own verification field says so"). Only a row that says it is verified keeps its address; everything else is dropped
  here, and ``people.find_via_broker`` then holds even that to the company's own domain.

What treg was charged is taken from what treg states (``_treg.charged_micro``, micro-USD) and not estimated, so the run's
meter shows the real figure. Failure is an expected state: a non-200 raises ``ApiUnavailable`` (the host and the status,
never the body or the token), the run's guard counts it, and three in a row open the circuit.
"""

from __future__ import annotations

import math
from typing import Any

import httpx

from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .config import USD_TO_EUR
from .gateway import DENY_HOSTS
from .llm import never_sent
from .peoplesearch import Found, PersonHit
from .urls import isolated_site, registrable_domain

TREG_HOST = "treg.to"
SEARCH_URL = f"https://{TREG_HOST}/call/treg.people.search"

# Providers in treg's routing plan for this endpoint whose accepted inputs do not include ``company_domain`` (read from the
# catalog 2026-10-04). A row one of them served says nothing about WHICH company unless it states one itself.
_NOT_COMPANY_SCOPED = frozenset({"wiza", "lusha", "aviato", "exa", "crustdata"})
_EXCLUDE = "wiza,lusha"        # the two that CAN be matched on the title we send, and would answer about any company

_NAME = ("full_name", "fullName", "name", "display_name", "displayName")
_FIRST, _LAST = ("first_name", "firstName", "given_name"), ("last_name", "lastName", "family_name", "surname")
_TITLE = ("title", "job_title", "jobTitle", "headline", "position", "current_title", "role")
_PROFILE = ("linkedin_url", "linkedinUrl", "linkedin", "profile_url", "profileUrl", "linkedin_profile_url", "url")
_EMAIL = ("work_email", "workEmail", "email")
_COMPANY_DOMAIN = ("company_domain", "companyDomain", "organization_domain", "domain", "company_website", "website")
_EMAIL_CHECKED = ("email_verified", "emailVerified", "email_status", "emailStatus", "verification_status",
                  "email_verification_status")
_VERIFIED = ("verified", "is_verified")         # of the person or the record as easily as of the address
_GOOD_STATUS = frozenset({"valid", "verified", "deliverable", "safe", "ok"})


def _first(row: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _verified(row: dict[str, Any]) -> bool:
    """The row's OWN claim that its address was checked: a flag set to true, or a status word that says deliverable. What
    it says of the address decides, one word against it is enough, and a bare ``verified`` counts only where it says none."""
    said = [row[key] for key in _EMAIL_CHECKED if row.get(key) not in (None, "")]
    if said:
        return all(value is True or (isinstance(value, str) and value.strip().lower() in _GOOD_STATUS) for value in said)
    return any(row.get(key) is True for key in _VERIFIED)


def hits_from_rows(rows: Any, domain: str, limit: int, *, require_company: bool = False) -> list[PersonHit]:
    """The providers' rows as :class:`PersonHit` s. A row without a name and a title is dropped; a row that states another
    company's domain than the one asked about is dropped too (a provider's data can name where a person USED to work).
    ``require_company``: the provider that served them was not asked about a company, so a row that states none is no
    evidence it is about this one, and is dropped."""
    hits: list[PersonHit] = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue                                  # one malformed row must not cost the others
        name = _first(row, _NAME) or " ".join(p for p in (_first(row, _FIRST), _first(row, _LAST)) if p)
        title = _first(row, _TITLE)
        if not name or not title:
            continue
        stated = isolated_site(_first(row, _COMPANY_DOMAIN) if "//" in _first(row, _COMPANY_DOMAIN)
                               else f"https://{_first(row, _COMPANY_DOMAIN)}")
        if stated and registrable_domain(stated) not in DENY_HOSTS and stated != domain:   # LinkedIn is no company site
            continue
        if require_company and stated != domain:
            continue
        email = _first(row, _EMAIL)
        hits.append(PersonHit(name=name, title=title, profile_url=_first(row, _PROFILE),
                              email=email if _verified(row) else "", email_verified=bool(email) and _verified(row)))
        if len(hits) >= limit:
            break
    return hits


# the most one treg call may plausibly cost; a figure above it is not a price
_MAX_CHARGE_EUR = 5.0


def _micro_usd(figure: Any) -> float | None:
    """A charge figure as treg states it (micro-USD), or None when it does not read as a finite, non-negative number —
    "26,000", "$0.08", an object, a JSON integer no float can hold, NaN, infinity, a refund. Read on its own: it used to
    raise inside the parsing boundary, which made the whole lookup unavailable, so the run booked nothing and dropped the
    people treg had served and billed. One rule for both places treg states it: a header of "nan" used to stand in the
    way of the body's own figure while a header of "garbage" let it through."""
    if figure in (None, "") or isinstance(figure, bool):       # JSON true/false is not a price (float(True) is 1.0)
        return None
    try:
        micro = float(figure)
    except (ValueError, TypeError, OverflowError):
        return None
    return micro if math.isfinite(micro) and micro >= 0 else None


def _charged_eur(*figures: Any) -> float | None:
    """What treg says it charged, in euro: the first of ``figures`` that reads as one (micro-USD: its header, then its
    routed answer's own, also when the header is no finite, non-negative number). A vendor's own number is believed only
    as far as it is a price (security plan int-04): NaN, infinity and a negative are no figure at all
    (:func:`_micro_usd`), and an absurd one books the contract's estimate instead (peoplesearch: charged None)."""
    micro = next((read for read in map(_micro_usd, figures) if read is not None), None)
    if micro is None:
        return None
    charged = round(micro / 1_000_000 * USD_TO_EUR, 6)
    return charged if 0.0 <= charged <= _MAX_CHARGE_EUR else None


class Treg:
    name = "treg"
    host = TREG_HOST

    def __init__(self, api: ApiClient, token: str, *, max_cost_usd: float = 0.10) -> None:
        if not token:
            raise ValueError("TREG_TOKEN is not set")
        self._api, self._token, self._max_cost = api, token, max_cost_usd

    async def aclose(self) -> None:
        await self._api.aclose()

    async def find(self, company: str, domain: str, titles: list[str], *, country: str = "",
                   limit: int = 5) -> Found:
        # one title, the first the persona names: treg's endpoint matches ONE, and every row is billed — the persona's
        # other titles are matched locally against what comes back (``people._select``)
        body: dict[str, Any] = {"company_domain": domain, "limit": limit}
        if titles:
            body["title"] = titles[0]
        if len(country) == 2:
            body["country"] = country.upper()
        headers_in: dict[str, str] = {}
        try:
            data = await self._api.post_json(
                SEARCH_URL, body, headers={"X-Treg-Token": self._token,
                                           "X-Treg-Route-Max-Cost": f"{self._max_cost:.4f}",
                                           "X-Treg-Route-Exclude": _EXCLUDE},
                headers_into=headers_in)
            with expected_shape("treg"):
                if not isinstance(data, dict):
                    raise ApiUnavailable("treg: the response was not a JSON object")
                output = data.get("output") or {}
                meta = data.get("_treg")
                meta = meta if isinstance(meta, dict) else {}      # a routing note that is no object is no note
                served_by = (headers_in.get("x-treg-served-by") or str(meta.get("served_by") or "")).lower()
                hits = hits_from_rows(output.get("people"), domain, limit,
                                      require_company=served_by.split(".")[0] in _NOT_COMPANY_SCOPED)
                charged = _charged_eur(headers_in.get("x-treg-cost-micro"), meta.get("charged_micro"))
        except Exception as exc:
            # a lookup that failed may still be billed, and the caller books it: what the header said where an answer
            # arrived, an error one too (before any body was read), and that it may have been served where it was sent
            # and no 4xx refused it
            exc.charged_eur = _charged_eur(headers_in.get("x-treg-cost-micro"))
            status = getattr(exc, "status", 0)          # 0: not answered, or answered 200 and then unreadable
            sent = bool(headers_in) or status > 0 or (isinstance(exc.__cause__, httpx.HTTPError)
                                                      and not never_sent(exc.__cause__))
            exc.served = sent and not 400 <= status < 500
            raise
        return Found(hits, charged)
