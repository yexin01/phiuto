"""CRM-ready output without a stored CRM token (docs/superpowers/specs/2026-09-24-phiuto-tech-
sellers-sweden-design.md, S0.4). A Swedish seller's CRM keys a company by its organisation number or
its domain; the export carried neither as a column. And a customer the seller listed by number was
matched as a *name*, so it never matched at all. Every company and person here is invented."""

import asyncio
import csv
import io
from types import SimpleNamespace

from phiuto.context import Ctx
from phiuto.deliver import CRM_PRESETS, to_crm_csv, to_csv
from phiuto.models import (
    Company, ContactRoute, Evidence, GoalSpec, Lead, ModelField, Person, ProductModel, RunResult,
)
from phiuto.qualify import assess_company
from phiuto.seed import Exclusions

OLD_HEADER = ["rank", "status", "route", "company", "website", "country", "person", "title", "contact_route",
              "confidence", "limited_by", "fit", "person_id", "timing", "top_signal", "why", "why_not",
              "opener", "sources", "profile_link_seen_in_search"]


def _result() -> RunResult:
    ev = Evidence(url="https://fiktivia.example/team", quote="Karin Syntetsson — Driftchef", grounded=True,
                  source_kind="company_site")
    person = Person(id="p", name="Karin Syntetsson", title="Driftchef", evidence=[ev],
                    contact_route=ContactRoute(kind="email", value="karin.syntetsson@fiktivia.example",
                                               scope="personal_work", evidence=ev))
    lead = Lead(id="l1", rank=1, status="qualifying",
                company=Company(id="c", name="=HYPERLINK(\"https://evil.example\")", domain="fiktivia.example",
                                website="https://fiktivia.example/", orgnr="402012-5797", country="Sweden"),
                person=person)
    other = Lead(id="l2", rank=2, status="company_only",
                 company=Company(id="d", name="Provet AB", domain="provet.example", website="https://provet.example/"))
    return RunResult(leads=[lead, other])


def _rows(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text.lstrip("﻿"))))


def test_the_old_columns_keep_their_order_and_the_new_ones_are_appended():
    header, *rows = _rows(to_csv(_result()))
    assert header[: len(OLD_HEADER)] == OLD_HEADER
    # C2 appends what each company's own pages load, after the CRM keys (tests/test_techstack.py)
    assert header[len(OLD_HEADER):] == ["orgnr", "domain", "stack"]
    assert rows[0][-3:] == ["402012-5797", "fiktivia.example", ""]
    assert rows[1][-3:] == ["", "provet.example", ""]


def test_every_crm_preset_has_its_header_one_row_per_lead_and_no_formula_cells():
    for preset, columns in CRM_PRESETS.items():
        header, *rows = _rows(to_crm_csv(_result(), preset))
        assert header == list(columns), preset
        assert len(rows) == 2, preset
        assert not any(cell.startswith("=") for row in rows for cell in row), preset


def test_the_hubspot_preset_keys_companies_on_domain_and_carries_the_number():
    header, first, second = _rows(to_crm_csv(_result(), "hubspot"))
    row = dict(zip(header, first))
    assert row["Company Domain Name"] == "fiktivia.example"
    assert row["Organisationsnummer"] == "402012-5797"
    assert (row["First Name"], row["Last Name"]) == ("Karin", "Syntetsson")
    assert row["Email"] == "karin.syntetsson@fiktivia.example"          # printed by the employer, observed
    assert dict(zip(header, second))["Email"] == ""                        # no person, no route: nothing invented


def test_an_unknown_preset_is_refused_by_name():
    try:
        to_crm_csv(_result(), "salesforce-magic")
    except ValueError as exc:
        assert "salesforce-magic" in str(exc)
    else:
        raise AssertionError("an unknown preset must be refused")


def test_a_company_the_seller_listed_by_number_is_refused_before_anything_is_fetched(settings):
    fetched: list[str] = []

    class _Gateway:
        async def fetch(self, url, **_kw):
            fetched.append(url)
            raise AssertionError("an excluded company must not cost a fetch")

    goal = GoalSpec(statement="", exclusions=["402012-5797"])
    ctx = Ctx(run_id="r1", s=settings, gw=_Gateway(),
              llm=SimpleNamespace(meter=SimpleNamespace(note_free=lambda *a, **k: None)),
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False))
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="reporting"), category=ModelField(value="software"))
    company = Company(id="c", name="Fiktivia Pumpar AB", domain="fiktivia.example",
                      website="https://fiktivia.example/", orgnr="4020125797")
    out = asyncio.run(assess_company(ctx, goal, model, company, Exclusions(goal)))
    assert out.reason_code == "excluded_by_seller" and fetched == []


def test_a_number_the_site_prints_is_checked_against_the_exclusions_too(settings):
    class _Gateway:
        async def fetch(self, url, **_kw):
            from phiuto.gateway import FetchResult
            html = ("<html><body><main><h1>Fiktivia Pumpar AB</h1><p>Vi tillverkar pumpar i Köping. " * 3
                    + "</p><footer>Org.nr 402012-5797</footer></main></body></html>")
            return FetchResult(url=url, final_url=url, html=html, fetched_at="2026-09-24T00:00:00+00:00")

    async def structured(*_a, **_k):
        from phiuto.schemas import CompanyAssessmentOut
        return CompanyAssessmentOut(is_operating_company=True, name="Fiktivia Pumpar AB", description="",
                                    description_quote="", sector="", country="", city="", employees="",
                                    employees_quote="", verdicts=[])
    goal = GoalSpec(statement="", exclusions=["402012-5797"])
    ctx = Ctx(run_id="r1", s=settings, gw=_Gateway(),
              llm=SimpleNamespace(structured=structured, meter=SimpleNamespace(note_free=lambda *a, **k: None)),
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False))
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="reporting"), category=ModelField(value="software"))
    company = Company(id="c", name="Fiktivia", domain="fiktivia.example", website="https://fiktivia.example/")
    out = asyncio.run(assess_company(ctx, goal, model, company, Exclusions(goal)))
    assert out.reason_code == "excluded_by_seller" and "402012-5797" in out.reason


def test_the_hubspot_status_column_is_ours_not_hubspots_lead_status():
    assert "Lead Status" not in CRM_PRESETS["hubspot"] and "Phiuto status" in CRM_PRESETS["hubspot"]
