"""``jobs.search`` for Sweden — the Swedish Public Employment Service's open job-ads API
(``identity/14`` §3.3, ``docs/adr/0012``).

A relevant job ad is the strongest timing signal the engine has (base weight 0.9, ``signals.py``),
and until now finding one cost a strong-model metered search per company. JobTech's JobSearch API
(``jobsearch.api.jobtechdev.se``) publishes every ad on Platsbanken **free, with no key**, and —
what makes it precise — carries the employer's **organisation number**. So it answers two
questions with no model and no search engine:

* *Is this company hiring for the seller's buyer right now?* — ``for_employer(orgnr)``: a dated,
  linkable signal, matched on the ad's headline and occupation against the persona's titles
  (``signals.role_terms``).
* *Which companies are?* — ``hiring_for(title)``: the organisation numbers the register tier puts
  first (archetype AR3 as an ordering weight, ``14`` §4.3).

Personal data: an ad names a recruiter (``application_contacts``) and its free-text body often
names more people. Neither is ever *received*: every request carries a field mask naming the only
fields read — the headline, the occupation label, the dates, the employer's name and number, and
the ad's public URL (verified against the live API 2026-09-21; the mask 2026-09-24).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .apiclient import ApiClient, expected_shape
from .htmltext import valid_orgnr

JOBTECH_HOST = "jobsearch.api.jobtechdev.se"
_SEARCH = f"https://{JOBTECH_HOST}/search"
# Only what _search reads, asked for by name. The API honours this flask-restx field mask (verified
# live 2026-09-24): the ad's free text and its application_contacts — the parts that name people —
# are then never sent to us at all, instead of being sent and not read.
_FIELDS = "hits{removed,headline,occupation{label},employer{name,organization_number},publication_date,webpage_url}"


@dataclass(frozen=True)
class JobAd:
    headline: str
    occupation: str
    employer: str
    orgnr: str            # "556012-3456"
    published: str        # ISO date
    url: str              # the ad's public page on Platsbanken


def orgnr_digits(orgnr: str) -> str:
    """The ten digits of a VALID organisation number, or "" — an invalid one must not key another
    employer's ads (``htmltext.valid_orgnr``)."""
    digits = re.sub(r"\D", "", orgnr or "")
    return digits if valid_orgnr(digits) else ""


class JobAds:
    def __init__(self, api: ApiClient) -> None:
        self.api = api

    async def _search(self, params: dict[str, str | int]) -> list[JobAd]:
        with expected_shape("JobTech JobSearch"):       # the request too: a body nested past the parser raises RecursionError
            data = await self.api.get_json(_SEARCH, params, headers={"accept": "application/json", "X-Fields": _FIELDS})
            ads: list[JobAd] = []
            for hit in data.get("hits") or []:
                if hit.get("removed"):
                    continue
                employer = hit.get("employer") or {}
                digits = orgnr_digits(str(employer.get("organization_number") or ""))
                if not digits:
                    continue                  # an ad from a private person or an unnumbered employer
                ads.append(JobAd(
                    headline=str(hit.get("headline") or "").strip(),
                    occupation=str((hit.get("occupation") or {}).get("label") or ""),
                    employer=str(employer.get("name") or "").strip(), orgnr=f"{digits[:6]}-{digits[6:]}",
                    published=str(hit.get("publication_date") or "")[:10], url=str(hit.get("webpage_url") or "")))
            return ads

    async def for_employer(self, orgnr: str, about: str = "", limit: int = 25) -> list[JobAd]:
        """This employer's live ads — narrowed to ``about`` (a job title) when given, because a
        large employer has dozens of ads and the first page is rarely the relevant one."""
        digits = orgnr_digits(orgnr)
        if not digits:
            return []
        params: dict[str, str | int] = {"employer": digits, "limit": limit}
        if about.strip():
            params["q"] = " ".join(about.split())
        return await self._search(params)

    async def hiring_for(self, title: str, limit: int = 100) -> list[JobAd]:
        title = " ".join(title.split())
        return await self._search({"q": title, "limit": limit}) if title else []
