"""The assessment cache (docs/PIPELINE-STEP-3-4 D8): same prompt, same store, one model call — and nothing personal kept."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.gateway import FetchResult
from phiuto.llm import Meter
from phiuto.models import Criterion
from phiuto.qualify import _ask_model
from phiuto.schemas import CompanyAssessmentOut, CriterionVerdictOut
from phiuto.store import Store, assessment_key

CRITERIA = [Criterion(id="C-q1", kind="hard", status="stated", text="Runs its own warehouse", test_hint="")]


def _page(text="We run our own warehouse. " * 20, url="https://acme.se/"):
    return FetchResult(url=url, final_url=url, status=200, html=f"<html><body><p>{text}</p></body></html>",
                       content_type="text/html", fetched_at="2026-10-04T00:00:00Z")


class LLM:
    def __init__(self, description="Warehousing"):
        self.calls, self.description = 0, description
        self.meter = Meter(budget_eur=4.0, settings=Settings(offline=True))

    async def structured(self, seam, system, user, schema, tier=""):
        self.calls += 1
        return CompanyAssessmentOut(is_operating_company=True, name="Acme", description=self.description,
                                    description_quote="", sector="", country="", city="", employees="",
                                    employees_quote="", verdicts=[CriterionVerdictOut(
                                        criterion_id="C-q1", verdict="pass", quote="", source_url="", reason="x")])


def _ctx(tmp_path, llm, store, **flags):
    return Ctx(run_id="r", s=Settings(offline=True, data_dir=tmp_path, **flags), store=store, gw=None, llm=llm)  # type: ignore[arg-type]


@pytest.fixture
def kept(tmp_path):
    return Store(tmp_path / "t.sqlite3")


def _ask(ctx, pages=None, hints="h"):
    return asyncio.run(_ask_model(ctx, CRITERIA, pages or [_page()], hints))


def test_the_same_prompt_asked_twice_costs_one_call(tmp_path, kept):
    llm = LLM()
    first = _ask(_ctx(tmp_path, llm, kept, assess_cache=True))
    second = _ask(_ctx(tmp_path, llm, kept, assess_cache=True))
    assert llm.calls == 1 and first == second
    assert llm.meter.lines["company.assess.cached"].calls == 1


def test_any_change_of_the_prompt_is_a_miss(tmp_path, kept):
    llm = LLM()
    ctx = _ctx(tmp_path, llm, kept, assess_cache=True)
    _ask(ctx)
    _ask(ctx, hints="another hint")
    _ask(ctx, pages=[_page("We run our own warehouse. " * 20 + "!")])
    assert llm.calls == 3
    assert assessment_key("s", "u") != assessment_key("s", "u2") != assessment_key("s2", "u")


def test_with_the_flag_off_the_store_is_never_read_or_written(tmp_path, kept):
    llm = LLM()
    _ask(_ctx(tmp_path, llm, kept, assess_cache=False))
    _ask(_ctx(tmp_path, llm, kept, assess_cache=False))
    assert llm.calls == 2 and kept._one("SELECT COUNT(*) AS n FROM assessments")["n"] == 0


def test_an_expired_or_unreadable_row_is_a_miss_and_the_unreadable_one_is_dropped(tmp_path, kept):
    llm = LLM()
    ctx = _ctx(tmp_path, llm, kept, assess_cache=True)
    _ask(ctx)
    old = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    kept._run("UPDATE assessments SET created_at=?", (old,))
    _ask(ctx)                                                       # expired: asked again
    assert llm.calls == 2
    kept._run("UPDATE assessments SET json='{not json', created_at=?", (datetime.now(timezone.utc).isoformat(),))
    _ask(ctx)
    assert llm.calls == 3
    row = kept._one("SELECT json FROM assessments")
    assert row is None or row["json"] != "{not json"


def test_a_personal_number_is_masked_in_what_is_kept(tmp_path, kept):
    llm = LLM(description="Founder born 19121212-1212 runs the firm")
    _ask(_ctx(tmp_path, llm, kept, assess_cache=True))
    assert "19121212-1212" not in kept._one("SELECT json FROM assessments")["json"]


def test_erasing_a_person_removes_the_proposals_read_from_their_companys_pages(tmp_path, kept):
    llm = LLM(description="Run by Karin Lindqvist-Testperson")
    _ask(_ctx(tmp_path, llm, kept, assess_cache=True))                   # acme.se
    other = LLM(description="Another firm")
    _ask(_ctx(tmp_path, other, kept, assess_cache=True), pages=[_page(url="https://other.se/")])
    assert kept._one("SELECT COUNT(*) AS n FROM assessments")["n"] == 2
    kept.erase_person("Karin Lindqvist-Testperson", "acme.se")
    left = kept._all("SELECT domain, json FROM assessments")
    assert [r["domain"] for r in left] == ["other.se"] and all("Lindqvist" not in r["json"] for r in left)


def test_a_person_named_in_another_companys_proposal_is_erased_too(tmp_path, kept):
    _ask(_ctx(tmp_path, LLM(description="Chair: Ylva Påhittad"), kept, assess_cache=True),
         pages=[_page(url="https://third.se/")])
    kept.erase_person("Ylva Påhittad", "acme.se")
    assert kept._one("SELECT COUNT(*) AS n FROM assessments")["n"] == 0


def test_the_sweep_removes_what_is_older_than_the_pages(tmp_path, kept):
    _ask(_ctx(tmp_path, LLM(), kept, assess_cache=True))
    kept.sweep(payload_days=0, result_days=365, now=datetime.now(timezone.utc) + timedelta(days=1))
    assert kept._one("SELECT COUNT(*) AS n FROM assessments")["n"] == 0


def test_a_store_that_cannot_answer_is_a_miss_not_an_error(tmp_path, kept):
    llm = LLM()
    ctx = _ctx(tmp_path, llm, kept, assess_cache=True)
    kept._db.execute("DROP TABLE assessments")
    _ask(ctx)
    assert llm.calls == 1


def test_two_runs_writing_the_same_key_leave_one_row(tmp_path, kept):
    async def main():
        ctx = _ctx(tmp_path, LLM(), kept, assess_cache=True)
        await asyncio.gather(*(_ask_model(ctx, CRITERIA, [_page()], "h") for _ in range(8)))
    asyncio.run(main())
    assert kept._one("SELECT COUNT(*) AS n FROM assessments")["n"] == 1


def test_erasure_finds_a_name_with_capital_accents_which_sqlite_lower_does_not_fold(tmp_path, kept):
    _ask(_ctx(tmp_path, LLM(description="Grundare: Östen Åkesson"), kept, assess_cache=True),
         pages=[_page(url="https://third.se/")])
    kept.erase_person("Östen Åkesson", "zzz.se")
    assert kept._one("SELECT COUNT(*) AS n FROM assessments")["n"] == 0


def test_an_expired_row_is_replaced_by_the_fresh_answer_not_ignored(tmp_path, kept):
    llm = LLM(description="first")
    ctx = _ctx(tmp_path, llm, kept, assess_cache=True)
    _ask(ctx)
    kept._run("UPDATE assessments SET created_at='2020-01-01T00:00:00+00:00'")
    llm.description = "second"
    _ask(ctx)
    _ask(ctx)                                                     # now served from the refreshed row
    assert llm.calls == 2 and "second" in kept._one("SELECT json FROM assessments")["json"]


def test_a_changed_model_is_a_new_key():
    assert assessment_key("s", "u", "gpt-a") != assessment_key("s", "u", "gpt-b")


def test_the_row_is_filed_under_the_company_not_under_wherever_its_page_redirected(tmp_path, kept):
    async def main():
        ctx = _ctx(tmp_path, LLM(), kept, assess_cache=True)
        await _ask_model(ctx, CRITERIA, [_page(url="https://parent-group.example/")], "h", "acme.se")
    asyncio.run(main())
    assert kept._one("SELECT domain FROM assessments")["domain"] == "acme.se"
