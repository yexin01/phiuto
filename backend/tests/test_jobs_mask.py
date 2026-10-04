"""JobTech's privacy rule moves to the source (docs/superpowers/specs/2026-09-24-phiuto-tech-
sellers-sweden-design.md, S0.5). An ad names its recruiter in ``application_contacts`` and often more
people in its free text. The rule was "never read"; with a field mask on every request it is "never
received" — the JobSearch API honours ``X-Fields`` (verified live 2026-09-24). A guard one layer
lower than the parser: the parser's discipline still holds if a mask is ever ignored upstream."""

import asyncio

import httpx

from phiuto.apiclient import ApiClient
from phiuto.jobs import JOBTECH_HOST, JobAds

RECRUITER = "Rut Rekryterarsson"          # invented


def _api(seen: list[httpx.Request]) -> ApiClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        # an upstream that IGNORES the mask and sends everything: the parser must still keep none of it
        return httpx.Response(200, json={"total": {"value": 1}, "hits": [{
            "headline": "Driftchef till Fiktivia", "occupation": {"label": "Driftchef"},
            "employer": {"name": "Fiktivia Pumpar AB", "organization_number": "4020125797", "url": None},
            "publication_date": "2026-09-20T08:00:00", "webpage_url": "https://arbetsformedlingen.se/ad/1",
            "description": {"text": f"Kontakta {RECRUITER} för frågor."},
            "application_contacts": [{"name": RECRUITER, "email": "rut@fiktivia.example"}]}]})
    return ApiClient({JOBTECH_HOST}, user_agent="PhiutoTest/0", min_interval_s=0.0,
                     transport=httpx.MockTransport(handler))


def test_every_job_ads_request_asks_only_for_the_fields_the_engine_reads():
    seen: list[httpx.Request] = []
    jobs = JobAds(_api(seen))
    asyncio.run(jobs.for_employer("402012-5797", about="Driftchef"))
    asyncio.run(jobs.hiring_for("Driftchef"))
    assert len(seen) == 2
    for request in seen:
        mask = request.headers.get("X-Fields", "")
        assert mask.startswith("hits{") and "employer{name,organization_number}" in mask
        assert "description" not in mask and "application_contacts" not in mask


def test_what_an_unmasked_answer_carries_about_people_is_never_kept():
    ads = asyncio.run(JobAds(_api([])).for_employer("402012-5797"))
    assert len(ads) == 1 and ads[0].headline == "Driftchef till Fiktivia"
    assert RECRUITER not in repr(ads) and "rut@" not in repr(ads)
