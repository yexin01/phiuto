"""The mark history (``phiuto/marks.py``, docs/adr/0024): appended to and never rewritten, the newest event current, each
with the company facts it was about, and the ``outcomes`` table kept beside it for the readers it already had."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from phiuto import marks, memory
from phiuto.deliver import CONFIDENCE_VERSION, PLAYBOOK_MATCH
from phiuto.outcomes import MARKS, REASONS, reason_allowed
from tests.conftest import CSRF, SITE, await_status

UI = Path(__file__).resolve().parent.parent / "phiuto" / "ui" / "run.js"
LEAD = {
    "id": "lead1",
    "company": {"name": "Acme AB", "domain": "acme.example", "origin": "register", "register_country": "SE",
                "sector": "Manufacture of machinery", "employees": "120", "description": "We make ACME-DESCRIPTION.",
                "orgnr": "556012-3456"},
    "person": {"name": "Karin Lindqvist-Testperson", "title": "Plant Manager",
               "contact_route": {"value": "karin@acme.example"}},
    "confidence": {"company_fit": 0.8, "person_identification": 0.6, "timing": 0.3, "headline": 0.5},
    "criteria": [{"criterion_id": "C-size", "verdict": "fail", "text": "CRITERION-TEXT", "reason": "MODEL-REASON"},
                 {"criterion_id": "C-geo", "verdict": "pass"}, {"criterion_id": "free text", "verdict": "fail"}],
    "why": ["A sentence a page wrote.", PLAYBOOK_MATCH + "Machine builders"],
}
FACTS = {"confidence_version": CONFIDENCE_VERSION, "company_fit": 0.8, "person_identification": 0.6, "timing": 0.3,
         "origin": "register", "segment": "machine-builders", "sector": "Manufacture of machinery",
         "size_band": "50-249", "country": "SE", "failed_criteria": ["C-size"]}


def _stored(store, run_id: str = "r1", leads: list | None = None) -> None:
    store.create_run(run_id, "https://nordlys.example", {})
    store.update_run(run_id, status="done", result_json={"leads": leads if leads is not None else [LEAD]})
    store.set_run_strategy(run_id, {"segments": [{"id": "machine-builders", "name": "Machine builders"}]})


def test_marks_are_appended_the_newest_is_current_and_outcomes_follows(store, settings):
    _stored(store)
    marks.record(store, settings, "r1", "lead1", "contact", actor="u1")
    marks.record(store, settings, "r1", "lead1", "meeting", actor="u1")

    assert [e.mark for e in marks.history(store)] == ["contact", "meeting"]
    assert [e.mark for e in marks.current(store)] == ["meeting"] == [e.mark for e in marks.current(store, "r1")]
    assert store.get_outcomes("r1") == {"lead1": "meeting"}

    assert marks.withdraw(store, settings, "r1", "lead1", actor="u1")
    assert not marks.withdraw(store, settings, "r1", "lead1")
    assert [e.mark for e in marks.history(store)] == ["contact", "meeting", marks.WITHDRAWN]
    assert marks.current(store) == [] and store.get_outcomes("r1") == {}

    marks.record(store, settings, "r1", "lead1", "won")
    assert [e.mark for e in marks.current(store)] == ["won"] and len(marks.history(store)) == 4
    assert marks.history(store, company_key="acme.example")[0].actor == "u1"
    assert marks.history(store, run_id="r2") == marks.current(store, "r2") == []


def test_a_mark_made_before_the_history_can_still_be_taken_back(store, settings):
    _stored(store)
    store.set_outcome("r1", "lead1", "meeting")
    assert marks.withdraw(store, settings, "r1", "lead1")
    assert store.get_outcomes("r1") == {} and [e.company_key for e in marks.history(store)] == ["acme.example"]


def test_a_mark_needs_a_lead_of_the_run_and_a_word_from_the_closed_sets(store, settings):
    _stored(store)
    _stored(store, "r2", leads=[{**LEAD, "id": "lead2"}])
    for run_id, lead_id in (("r1", "lead2"), ("r1", ""), ("r1", "nobody"), ("nowhere", "lead1")):
        with pytest.raises(marks.UnknownLead):
            marks.record(store, settings, run_id, lead_id, "won")
    for mark, reason in (("Won", ""), (marks.WITHDRAWN, ""), ("won", "too_small"), ("bad_fit", "they were rude")):
        with pytest.raises(ValueError):
            marks.record(store, settings, "r1", "lead1", mark, reason=reason)
    assert marks.history(store) == [] and store.get_outcomes("r1") == {} and memory.companies(store) == []

    assert set(REASONS) <= MARKS and all(reason_allowed("bad_fit", r) for r in REASONS["bad_fit"])
    assert reason_allowed("won", "") and not reason_allowed("won", "other")


def test_the_facts_are_about_the_company_and_outlive_the_runs_result(store, settings):
    _stored(store)
    event = marks.record(store, settings, "r1", "lead1", "bad_fit", reason="too_big")
    assert (event.facts, event.company_key, event.reason) == (FACTS, "acme.example", "too_big")
    assert re.fullmatch(r"[0-9a-f]{16}", event.manifest)
    kept = json.dumps(asdict(event))
    for said in ("Karin", "Plant Manager", "karin@", "ACME-DESCRIPTION", "CRITERION-TEXT", "MODEL-REASON",
                 "A sentence a page wrote", "556012", "free text"):
        assert said not in kept, said

    store.write("UPDATE runs SET created_at=?", ((datetime.now(timezone.utc) - timedelta(days=200)).isoformat(),))
    store.sweep(payload_days=2, result_days=180)
    assert store.get_run("r1")["result"] is None
    assert marks.history(store)[0].facts == FACTS

    # a deal is won months later: the company and what was known of it are carried forward
    late = marks.record(store, settings, "r1", "lead1", "won")
    assert (late.facts, late.company_key) == (FACTS, "acme.example")
    assert [(c["name"], c["state"]) for c in memory.companies(store)] == [("Acme AB", "customer")]
    with pytest.raises(marks.UnknownLead):
        marks.record(store, settings, "r1", "never-marked", "won")


@pytest.mark.parametrize("employees, band", [
    ("", ""), ("unknown", ""), ("0", ""), ("7", "1-9"), ("10", "10-49"), ("20-49", "10-49"), ("about 120", "50-249"),
    ("1 200", "250+"), ("1,200 employees", "250+"), ("250+", "250+"),
])
def test_the_size_band_is_computed_from_the_head_count_on_file(employees, band):
    assert marks.size_band(employees) == band


def test_a_sector_that_names_somebody_or_reads_as_a_sentence_is_not_kept(store, settings):
    for sector in ("Run by Anna Svensson", "We build machines. Ask us", "info@acme.example", "x " * 9):
        assert marks.facts_of({}, {"company": {"sector": sector}})["sector"] == "", sector
    assert marks.facts_of({}, {})["country"] == ""
    assert marks.facts_of({}, {"company": {"country": "Sweden"}})["country"] == "SE"


def test_the_api_records_a_reason_and_takes_a_mark_back(serve, settings):
    client = serve()
    run_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 4}}, headers=CSRF).json()["run_id"]
    await_status(client, run_id, "done")
    lead = client.get(f"/api/runs/{run_id}").json()["result"]["leads"][0]
    url = f"/api/runs/{run_id}/leads/{lead['id']}/outcome"
    store = client.app.state.workspaces.store_for("local")

    refused = client.post(url, json={"mark": "bad_fit", "reason": "rude"}, headers=CSRF)
    assert refused.status_code == 400 and refused.json()["code"] == "bad_reason" and "rude" not in refused.text
    assert client.post(url, json={"mark": "won", "reason": "other"}, headers=CSRF).status_code == 400
    missing = client.post(f"/api/runs/{run_id}/leads/nobody/outcome", json={"mark": "won"}, headers=CSRF)
    assert missing.status_code == 404 and missing.json()["code"] == "not_found"
    assert marks.history(store) == []

    assert client.post(url, json={"mark": "bad_fit", "reason": "wrong_geo"}, headers=CSRF).json() == {"ok": True}
    event = marks.current(store, run_id)[0]
    assert (event.reason, event.actor, event.company_key) == ("wrong_geo", "local", lead["company"]["domain"])
    assert event.facts["company_fit"] == lead["confidence"]["company_fit"]
    assert lead["person"]["name"] not in json.dumps(asdict(event), ensure_ascii=False)

    assert client.delete(url, headers=CSRF).json() == {"ok": True}
    assert client.delete(url, headers=CSRF).json() == {"ok": False}
    assert client.get(f"/api/runs/{run_id}").json()["outcomes"] == {}
    assert client.delete(f"/api/runs/{'0' * 12}/leads/{lead['id']}/outcome", headers=CSRF).status_code == 404


def test_the_engines_page_offers_every_reason():
    page = UI.read_text(encoding="utf-8")
    for code in (code for reasons in REASONS.values() for code in reasons):
        assert f'"{code}"' in page or f"{code}:" in page, code
