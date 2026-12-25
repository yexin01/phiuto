"""A lead's company name is the model's reading of the company's own pages (``qualify.assess_company``), and a public
scout prints it as it is — so in visitor mode the name may only change to one that is not a person's (B2f; B2 review
privacy-05, ledger Rulings 15, 47 and 61).

The candidate's search-time name already passed Ruling 61's check, and every ``Rejected`` is built from
``company.name``: the one place to hold the line is where the name changes. A reading that looks like a person's name is
accepted only when that very string, found verbatim on a page Phiuto fetched, states a registered company by Ruling 61's
markers — a legal form beside the name ("Karin Lindqvist Konsult AB"), or a labelled, valid organisation, VAT or
register number inside it — while an organisation number elsewhere on the page says the SITE is a company, not that the
model's words for it are the company's name. Hosted and local runs keep the model's reading.

Every company and person here is invented; no network, no model."""

from __future__ import annotations

import asyncio
import dataclasses
from types import SimpleNamespace

import pytest

from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.gateway import FetchResult
from phiuto.models import Company, Criterion, GoalSpec, ModelField, ProductModel, Rejected
from phiuto.qualify import assess_company
from phiuto.schemas import CompanyAssessmentOut, CriterionVerdictOut
from phiuto.seed import Exclusions

SITE = "https://lindqvistkonsult.example/"
SEARCHED_AS = "Lindqvist Verkstadskonsult"


def page(*lines: str, title: str = "") -> str:
    body = "".join(f"<p>{line}</p>" for line in lines)
    filler = "<p>" + "Vi hjälper verkstäder att planera underhåll, mäta stillestånd och korta ledtider. " * 4 + "</p>"
    return f"<html><head><title>{title}</title></head><body><main><h1>Välkommen</h1>{body}{filler}</main></body></html>"


def served(html: str) -> FetchResult:
    return FetchResult(url=SITE, final_url=SITE, html=html, fetched_at="2026-09-30T00:00:00+00:00")


class Gateway:
    def __init__(self, html: str) -> None:
        self.html = html

    async def fetch(self, url: str, **_kw: object) -> FetchResult:
        if url.rstrip("/") == SITE.rstrip("/"):
            return served(self.html)
        return FetchResult(url=url, final_url=url, outcome="error", detail="not served")


async def _answer(value: object) -> object:
    return value


def assess(settings: Settings, html: str, read_as: str, *, verdict: str = "pass") -> Company | Rejected:
    """``assess_company`` over one page of the candidate's own site, with the model reading its name as ``read_as``."""
    out = CompanyAssessmentOut(
        is_operating_company=True, name=read_as, description="", description_quote="", sector="", country="",
        city="", employees="", employees_quote="",
        verdicts=[CriterionVerdictOut(criterion_id="C-q1", verdict=verdict, quote="Vi hjälper verkstäder",
                                      source_url=SITE, reason="stated on the site")])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="underhållsplanering"), category=ModelField(value="software"))
    goal = GoalSpec(statement="", criteria=[Criterion(id="C-q1", text="Serves workshops", kind="hard",
                                                      test_hint="home page")])
    llm = SimpleNamespace(structured=lambda *a, **k: _answer(out),
                          meter=SimpleNamespace(note_free=lambda *a, **k: None))
    ctx = Ctx(run_id="r1", s=settings, gw=Gateway(html), llm=llm,
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False))
    company = Company(id="c", name=SEARCHED_AS, domain="lindqvistkonsult.example", website=SITE, origin="search")
    found = asyncio.run(assess_company(ctx, goal, model, company, Exclusions(goal)))
    return found if isinstance(found, Rejected) else found.company


@pytest.fixture
def visitor(settings: Settings) -> Settings:
    return dataclasses.replace(settings, visitor=True, people=False)


def test_a_person_read_as_the_company_is_not_the_companys_name_in_a_visitors_scout(visitor):
    html = page("Karin Lindqvist", "Karin Lindqvist har arbetat med underhåll i tjugo år.")
    assert assess(visitor, html, "Karin Lindqvist").name == SEARCHED_AS


def test_an_organisation_number_on_the_page_does_not_make_a_persons_name_the_companys(visitor):
    html = page("Karin Lindqvist", "Organisationsnummer: 556677-8899")
    assert assess(visitor, html, "Karin Lindqvist").name == SEARCHED_AS


def test_a_registered_name_with_its_legal_form_on_the_page_is_the_companys_name(visitor):
    html = page("© 2026 Karin Lindqvist Konsult AB", "Vi är ett litet konsultbolag.")
    assert assess(visitor, html, "Karin Lindqvist Konsult AB").name == "Karin Lindqvist Konsult AB"


def test_a_brand_the_model_reads_off_the_page_is_the_companys_name(visitor):
    html = page("Hallsta Verkstad", "Hallsta Verkstad servar pumpar sedan 1974.", title="Hallsta Verkstad")
    assert assess(visitor, html, "Hallsta Verkstad").name == "Hallsta Verkstad"


@pytest.mark.parametrize("read_as", ["Volvo Cars", "for", "Norge"])
def test_a_client_or_a_stray_word_a_page_prints_is_not_the_companys_name(settings, read_as):
    html = page("Vi levererar till Volvo Cars och exporterar till Norge.", "Underhåll för industrin.",
                title="Lindqvist Verkstadskonsult")
    assert assess(settings, html, read_as).name == SEARCHED_AS


@pytest.mark.parametrize("read_as", ["Lindqvist Konsult", "Lindqvist Group"])
def test_a_name_with_a_word_of_the_domain_is_taken(settings, read_as):
    assert assess(settings, page(f"{read_as} hjälper verkstäder."), read_as).name == read_as


def test_a_name_not_on_any_page_is_never_taken(visitor, settings):
    html = page("Hallsta Verkstad servar pumpar sedan 1974.")
    for mode in (visitor, settings):
        assert assess(mode, html, "Nordic Pump Group").name == SEARCHED_AS


def test_what_is_rejected_is_rejected_under_the_search_time_name_in_a_visitors_scout(visitor):
    html = page("Karin Lindqvist", "Karin Lindqvist har arbetat med underhåll i tjugo år.")
    rejected = assess(visitor, html, "Karin Lindqvist", verdict="fail")
    assert isinstance(rejected, Rejected) and rejected.company_name == SEARCHED_AS


def test_a_hosted_or_local_run_keeps_the_models_reading(settings):
    html = page("Karin Lindqvist", "Karin Lindqvist har arbetat med underhåll i tjugo år.")
    assert assess(settings, html, "Karin Lindqvist").name == "Karin Lindqvist"
