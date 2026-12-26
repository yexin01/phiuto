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
    assert header[len(OLD_HEADER):] == ["orgnr", "domain", "stack", "sources_read_on"]
    assert rows[0][-4:-1] == ["402012-5797", "fiktivia.example", ""]
    assert rows[1][-4:-1] == ["", "provet.example", ""]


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


# ── docs/PIPELINE-STEP-5-6-7 V3: the triage columns and the route ──────────────────────────────────────────────────
import random                                                                    # noqa: E402
import re                                                                        # noqa: E402

import pytest                                                                    # noqa: E402

from phiuto.deliver import CRM_TRIAGE_HEADERS, csv_safe                           # noqa: E402
from phiuto.models import Approach, Confidence, Routing                          # noqa: E402


def _triaged_result() -> RunResult:
    result = _result()
    lead = result.leads[0]
    lead.routing = Routing(route="personal_priority", reason="x")
    lead.confidence = Confidence(headline=0.84, timing=0.6)
    lead.approach = Approach(angle="Open with their hiring of a sustainability lead")
    return result


@pytest.mark.parametrize("preset", sorted(CRM_PRESETS))
def test_the_triage_columns_come_after_every_column_a_preset_already_had(preset):
    old_header, *old_rows = _rows(to_crm_csv(_triaged_result(), preset))
    header, *rows = _rows(to_crm_csv(_triaged_result(), preset, triage=True))
    assert header == [*old_header, *CRM_TRIAGE_HEADERS[preset]] and len(rows) == len(old_rows)
    for old, new in zip(old_rows, rows):
        assert new[:len(old)] == old                                    # nothing a saved import mapping reads moved
    first = dict(zip(header, rows[0]))
    assert first[CRM_TRIAGE_HEADERS[preset][0]] == "personal_priority"
    assert first[CRM_TRIAGE_HEADERS[preset][1]] == "0.84" and first[CRM_TRIAGE_HEADERS[preset][2]] == "0.60"
    assert first[CRM_TRIAGE_HEADERS[preset][3]].startswith("Open with their hiring")
    assert dict(zip(header, rows[1]))[CRM_TRIAGE_HEADERS[preset][0]] == ""            # a lead with no route and no approach


def test_every_triage_cell_goes_through_the_formula_guard():
    result = _triaged_result()
    result.leads[0].approach.angle = "=cmd|' /C calc'!A0"
    cells = _rows(to_crm_csv(result, "hubspot", triage=True))[1]
    assert not any(cell[:1] in ("=", "+", "-", "@", "\t", "\r") for cell in cells if cell)


@pytest.mark.parametrize("seed", range(10))
def test_injection_payloads_in_the_triage_cells_are_neutralised_and_the_file_parses(seed):
    rng = random.Random(seed)
    result = _triaged_result()
    payloads = ["=1+1", "+1", "-2", "@SUM(A1)", "\t=x", "\r=x", "a,b", 'q"uote', "line\nbreak", "😀=x", "＝全角", ""]
    for lead in result.leads:
        lead.approach = Approach(angle=rng.choice(payloads))
        lead.routing = Routing(route=rng.choice(["personal_priority", "skip"]), reason="x")
    for preset in CRM_PRESETS:
        rows = _rows(to_crm_csv(result, preset, triage=True))
        assert len({len(r) for r in rows}) == 1
        assert not any(c[:1] in ("=", "+", "-", "@", "\t", "\r") for r in rows[1:] for c in r if c)


def test_five_thousand_leads_are_written_at_once():
    import time
    result = _triaged_result()
    result.leads = [result.leads[0].model_copy(update={"id": f"l{i}", "rank": i}) for i in range(5000)]
    started = time.perf_counter()
    text = to_crm_csv(result, "hubspot", triage=True)
    assert time.perf_counter() - started < 3.0 and text.count("\n") >= 5000


@pytest.mark.parametrize("value", ["Acme;=1+1", "Acme ;=WEBSERVICE(B1)", "\n=1+1", "\uff1d1+1", "x\t@SUM(A1)", "a;-1",
                                   "b\r\n+1", "c;\uff0b1"])
def test_no_cell_starts_a_formula_however_a_spreadsheet_splits_it(value):
    formula = ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")
    assert not any(cell.startswith(formula) for cell in re.split(r"[;\t\r\n]", csv_safe(value)))


def test_text_that_starts_no_formula_is_written_as_it_is():
    said = "Acme; Oslo - 2 sites, a@b.example, -5 % later"
    assert csv_safe(said) == said
