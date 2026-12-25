"""Company memory (``phiuto/memory.py``, docs/adr/0024): what a run delivered is not found again, what the seller said
about a company decides whether and why it is skipped, and the memory is one workspace's own."""

from __future__ import annotations

import asyncio
import random
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from phiuto import marks, memory
from phiuto.config import Settings
from phiuto.models import RunOptions, RunResult, short_id
from phiuto.store import Store
from phiuto.urls import isolated_site
from tests.conftest import CSRF, SITE, _run, hosted_config, join

TODAY = datetime.now(timezone.utc).date()
KARIN = "Karin Lindqvist-Testperson"


def _domains(result: RunResult) -> set[str]:
    return {lead.company.domain for lead in result.leads}


def _skipped(result: RunResult) -> dict[str, tuple[str, str]]:
    return {r.domain: (r.reason_code, r.reason) for r in result.rejected if r.stage == "memory"}


def _remember(store, settings, domain: str, name: str, mark: str = "contact", reason: str = "") -> str:
    """A company remembered through a mark on a one-lead run, without running the engine. Returns the run's id."""
    run_id = short_id(domain)
    store.create_run(run_id, "https://nordlys.example", {})
    store.update_run(run_id, status="done",
                     result_json={"leads": [{"id": "lead1", "company": {"domain": domain, "name": name}}]})
    marks.record(store, settings, run_id, "lead1", mark, reason=reason)
    return run_id


def _row(store, domain: str) -> dict:
    return next(row for row in memory.companies(store) if row["company_key"] == domain)


def test_a_second_run_skips_what_the_first_delivered_and_says_so(run_engine, store):
    first_run, first = run_engine(n_leads=4)
    delivered = _domains(first)
    assert delivered and not _skipped(first)
    assert first.gap_report.skipped_known == 0 and "already know" not in first.gap_report.narrative
    assert {row["company_key"] for row in memory.companies(store)} == delivered
    assert {row["first_run_id"] for row in memory.companies(store)} == {first_run["id"]}

    _run_two, second = run_engine(n_leads=4)

    assert not _domains(second) & delivered
    assert set(_skipped(second)) == delivered
    assert {code for code, _ in _skipped(second).values()} == {"already_delivered"}
    assert second.gap_report.skipped_known == len(delivered)
    assert f"Skipped {len(delivered)} companies you already know" in second.gap_report.narrative
    assert second.gap_report.funnel[0].count == len(_domains(second) | {r.domain for r in second.rejected
                                                                        if r.stage != "memory"})
    # a skipped company cost nothing to assess, and what the second run delivered is remembered too
    assert {row["company_key"] for row in memory.companies(store)} == delivered | _domains(second)


def test_include_seen_searches_the_remembered_companies_again(settings, run_engine, store):
    settings.history = False        # or the second search starts with what the first one's sources yielded
    _first_run, first = run_engine(n_leads=4)
    second_run, second = run_engine(n_leads=4, include_seen=True)

    assert _domains(second) == _domains(first) and not _skipped(second)
    assert {row["last_run_id"] for row in memory.companies(store)} == {second_run["id"]}
    assert {row["first_run_id"] for row in memory.companies(store)} == {_first_run["id"]}


def test_a_restored_company_is_found_again_and_a_marked_one_says_why(run_engine, store, settings):
    first_run, first = run_engine(n_leads=4)
    restored, dismissed = first.leads[0], first.leads[1]
    marks.record(store, settings, first_run["id"], dismissed.id, "bad_fit", reason="too_small")
    assert memory.forget(store, f"https://www.{restored.company.domain}/")
    assert not memory.forget(store, restored.company.domain)

    _second_run, second = run_engine(n_leads=4)

    assert restored.company.domain in _domains(second)
    assert restored.company.domain not in _skipped(second)
    assert _skipped(second)[dismissed.company.domain] == ("already_known", "You dismissed this company.")


@pytest.mark.parametrize("mark, reason, state", [
    ("won", "", "customer"), ("bad_fit", "", "dismissed"), ("bad_fit", "competitor", "dismissed"),
    ("bad_fit", "already_customer", "customer"), ("skip", "", "dismissed"), ("contact", "", "delivered"),
    ("meeting", "", "delivered"), ("lost", "", "delivered"), ("wrong_person", "", "delivered"),
    ("no_route", "", "delivered"),
])
def test_what_each_mark_says_about_the_company(store, settings, mark, reason, state):
    _remember(store, settings, "acme.example", "Acme AB", mark, reason)
    assert _row(store, "acme.example")["state"] == state == memory.state_of(mark, reason)
    assert state in memory.STATES


def test_a_withdrawn_mark_takes_its_state_back_but_never_brings_back_a_restored_company(store, settings):
    run_id = _remember(store, settings, "acme.example", "Acme AB", "bad_fit")
    assert marks.withdraw(store, settings, run_id, "lead1")
    assert _row(store, "acme.example")["state"] == "delivered"

    marks.record(store, settings, run_id, "lead1", "bad_fit")
    assert memory.forget(store, "acme.example")
    assert marks.withdraw(store, settings, run_id, "lead1")
    assert memory.companies(store) == []


def test_a_snooze_skips_until_its_day_and_ends_with_the_next_delivery(run_engine, store):
    _first_run, first = run_engine(n_leads=4)
    snoozed = first.leads[0].company.domain
    assert memory.snooze(store, snoozed, TODAY + timedelta(days=30))
    assert not memory.snooze(store, "unknown.example", TODAY + timedelta(days=30))
    for wrong in (TODAY, TODAY - timedelta(days=1), TODAY + timedelta(days=731)):
        with pytest.raises(ValueError):
            memory.snooze(store, snoozed, wrong)

    _second_run, second = run_engine(n_leads=4)
    code, said = _skipped(second)[snoozed]
    assert code == "already_known" and (TODAY + timedelta(days=30)).isoformat() in said

    store.write("UPDATE company_memory SET until=? WHERE company_key=?", (TODAY.isoformat(), snoozed))
    assert not _row(store, snoozed)["skipped"]
    _third_run, third = run_engine(n_leads=4)
    assert snoozed in _domains(third)
    assert (_row(store, snoozed)["state"], _row(store, snoozed)["until"]) == ("delivered", "")


def test_delivery_keeps_the_state_the_seller_gave(run_engine, store, settings):
    first_run, first = run_engine(n_leads=4)
    marks.record(store, settings, first_run["id"], first.leads[0].id, "won")
    run_engine(n_leads=4, include_seen=True)
    assert _row(store, first.leads[0].company.domain)["state"] == "customer"


def test_the_target_list_does_not_bring_back_a_remembered_company(run_engine, store, settings):
    _remember(store, settings, "hallsta-verkstad.example", "Hallsta Verkstad AB")
    _run_one, result = run_engine(n_leads=4, target_list=["hallsta-verkstad.example"])
    assert "hallsta-verkstad.example" not in _domains(result)
    assert "hallsta-verkstad.example" in _skipped(result)


def test_a_company_remembered_by_its_punycode_spelling_is_still_known():
    """Discovery asks with the domain in its own script; a key written before that was so is the same company."""
    row = {"company_key": "xn--keri-poa.example", "name": "Åkeri AB", "state": "delivered", "until": ""}
    known = memory.KnownDomains("nordlys.example", {row["company_key"]: row})
    assert "åkeri.example" in known and "akeri.example" not in known
    assert [r.domain for r in known.skipped()] == ["åkeri.example"]


def test_a_public_scout_neither_reads_nor_writes_the_memory(settings, store):
    _remember(store, settings, "hallsta-verkstad.example", "Hallsta Verkstad AB", "bad_fit")
    before = memory.companies(store)
    visitor = replace(settings, visitor=True, people=False)

    run = asyncio.run(_run(visitor, store, RunOptions(n_leads=3)))

    assert run["status"] == "done", run["error"]
    result = RunResult.model_validate(run["result"])
    assert result.leads and not _skipped(result) and result.gap_report.skipped_known == 0
    assert memory.companies(store) == before


def test_the_setting_switches_the_memory_off(settings, store, run_engine):
    assert Settings().memory
    settings.memory = False
    settings.history = False        # or the second search starts with what the first one's sources yielded
    _first_run, first = run_engine(n_leads=4)
    assert memory.companies(store) == []
    _second_run, second = run_engine(n_leads=4)
    assert _domains(second) == _domains(first) and not _skipped(second)


def test_taking_a_mark_back_leaves_what_another_run_still_says(store, settings):
    _remember(store, settings, "acme.example", "Acme AB", "won")
    store.create_run("second", "https://nordlys.example", {})
    store.update_run("second", status="done",
                     result_json={"leads": [{"id": "lead1", "company": {"domain": "acme.example", "name": "Acme AB"}}]})
    marks.record(store, settings, "second", "lead1", "skip")
    assert _row(store, "acme.example")["state"] == "dismissed"
    assert marks.withdraw(store, settings, "second", "lead1")
    assert _row(store, "acme.example")["state"] == "customer"


def test_after_any_run_of_marks_the_memory_says_what_the_newest_standing_one_does(store, settings):
    """Marks and withdrawals on one company's leads in three runs, in a seeded random order."""
    pick = random.Random(20260924)
    runs = ["r1", "r2", "r3"]
    for run_id in runs:
        store.create_run(run_id, "https://nordlys.example", {})
        store.update_run(run_id, status="done", result_json={"leads": [
            {"id": lead, "company": {"domain": "acme.example", "name": "Acme AB"}} for lead in ("lead1", "lead2")]})
    said = [("won", ""), ("skip", ""), ("contact", ""), ("bad_fit", "competitor"), ("bad_fit", "already_customer")]
    standing: dict[tuple[str, str], tuple[int, str, str]] = {}
    for step in range(300):
        lead = (pick.choice(runs), pick.choice(("lead1", "lead2")))
        if pick.random() < 0.4:
            marks.withdraw(store, settings, *lead)
            standing.pop(lead, None)
        else:
            mark, reason = pick.choice(said)
            marks.record(store, settings, *lead, mark, reason=reason)
            standing[lead] = (step, mark, reason)
        if not memory.companies(store):
            assert not standing
            continue
        newest = max(standing.values(), default=(0, "", ""))
        assert _row(store, "acme.example")["state"] == memory.state_of(newest[1], newest[2]), step


def test_what_was_marked_while_memory_was_off_is_read_when_it_is_on_again(store, settings):
    off = replace(settings, memory=False)
    _remember(store, settings, "kept.example", "Kept AB", "bad_fit")
    taken_back = _remember(store, settings, "back.example", "Back AB", "bad_fit")
    snoozed = _remember(store, settings, "later.example", "Later AB")
    _remember(store, off, "new.example", "New AB", "won")
    marks.withdraw(store, off, taken_back, "lead1")
    marks.record(store, off, snoozed, "lead1", "skip")
    store.write("UPDATE company_memory SET state='snoozed', until=?, last_seen='9999-01-01' WHERE company_key=?",
                ((TODAY + timedelta(days=9)).isoformat(), "later.example"))
    before = memory.companies(store)
    assert {row["company_key"] for row in before} == {"kept.example", "back.example", "later.example"}, "off: no write"

    again = Store(store.path, keeps_memory=False)               # still off: still nothing
    assert memory.companies(again) == before
    again.close()
    on = Store(store.path)
    states = {row["company_key"]: row["state"] for row in memory.companies(on)}
    assert states == {"kept.example": "dismissed", "back.example": "delivered", "later.example": "snoozed",
                      "new.example": "customer"}
    assert memory.forget(on, "new.example")
    on.close()
    once = Store(store.path)                                    # read once: a restored company stays restored
    assert "new.example" not in {row["company_key"] for row in memory.companies(once)}
    once.close()


def test_an_erasure_before_memory_is_on_again_is_not_written_back(store, settings):
    off = replace(settings, memory=False)
    run_id = _remember(store, off, "karin-lindqvist.example", "Karin Lindqvist Konsult", "bad_fit")
    _remember(store, off, "acme.example", "Acme AB", "won")
    store.erase_person("Karin Lindqvist", "karin-lindqvist.example")
    store.write("UPDATE runs SET result_json=NULL WHERE id=?", (run_id,))       # and its result is long swept
    on = Store(store.path)
    assert [row["company_key"] for row in memory.companies(on)] == ["acme.example"]
    on.close()


def test_a_public_scouts_marks_are_never_noted_for_a_later_memory(store, settings):
    visitor = replace(settings, visitor=True, memory=False)
    _remember(store, visitor, "acme.example", "Acme AB", "bad_fit")
    on = Store(store.path)
    assert memory.companies(on) == []
    on.close()


@pytest.mark.parametrize("domain", ["straße.example", "müller.example", "İstanbul.example", "WWW.Acme.Example."])
def test_a_company_is_remembered_in_the_spelling_discovery_asks_with(store, settings, domain):
    asked = isolated_site(domain)                       # what ``Company.domain`` holds, and discovery asks with
    _remember(store, settings, asked, "Acme AB")
    assert asked in memory.known_companies(store, settings, RunOptions(), "nordlys.example")


def test_the_sweep_keeps_the_memory_and_the_history_for_two_years(store, settings):
    _remember(store, settings, "old.example", "Old AB")
    _remember(store, settings, "young.example", "Young AB")
    now = datetime.now(timezone.utc)
    for column, table, key in (("last_seen", "company_memory", "old.example"), ("ts", "mark_events", "old.example")):
        store.write(f"UPDATE {table} SET {column}=? WHERE company_key=?",
                    ((now - timedelta(days=731)).isoformat(timespec="seconds"), key))

    swept = store.sweep(payload_days=2, result_days=180, now=now + timedelta(seconds=5))

    assert (swept["company_memory"], swept["mark_events"]) == (1, 1)
    assert [row["company_key"] for row in memory.companies(store)] == ["young.example"]
    assert [event.company_key for event in marks.history(store)] == ["young.example"]


def test_the_export_holds_both_tables(store, settings):
    _remember(store, settings, "acme.example", "Acme AB", "won")
    out = store.export_all()
    assert [row["company_key"] for row in out["company_memory"]] == ["acme.example"]
    assert [row["mark"] for row in out["mark_events"]] == ["won"]


def test_an_erasure_takes_the_name_out_and_forgets_a_company_that_is_the_person(store, settings):
    # a sole trader on their own domain, a firm that only carries the name, and one that does not
    _remember(store, settings, "karin-lindqvist.example", "Karin Lindqvist Konsult", "bad_fit")
    _remember(store, settings, "lindqvist-bygg.example", "Karin Lindqvist Bygg AB")
    _remember(store, settings, "acme.example", "Acme AB")

    store.erase_person("Karin Lindqvist", "karin-lindqvist.example")

    rows = {row["company_key"]: row["name"] for row in memory.companies(store)}
    assert set(rows) == {"lindqvist-bygg.example", "acme.example"}
    assert "Karin" not in rows["lindqvist-bygg.example"] and rows["acme.example"] == "Acme AB"
    events = marks.history(store)
    assert len(events) == 3 and events[0].company_key == "" and events[0].facts == {}
    assert events[1].company_key == "lindqvist-bygg.example"
    assert "karin" not in str(store.export_all()["mark_events"]).lower()
    ledger = [e for e in store.events_after("workspace", 0) if e["kind"] == "erasure_applied"]
    assert ledger[-1]["data"]["feature_rows"] >= 2


def test_a_customer_of_a_hosting_platform_is_remembered_by_its_own_name(store, settings):
    # discovery keys such a company on its own name under the platform's (``urls.isolated_site``); remembered by the
    # platform's name it would never be recognised again, and every neighbour would share what was said about it
    _remember(store, settings, "hallsta-verkstad.wixsite.com", "Hallsta Verkstad", "bad_fit")
    _remember(store, settings, "karin-lindqvist.wixsite.com", "Karin Lindqvist Konsult")
    _remember(store, settings, "nordsmide.wixsite.com", "Nordsmide")

    known = memory.known_companies(store, settings, RunOptions(), "nordlys.example")
    assert "hallsta-verkstad.wixsite.com" in known and "karin-lindqvist.wixsite.com" in known
    assert "nagon-annan.wixsite.com" not in known and "wixsite.com" not in known
    assert {r.domain: r.reason_code for r in known.skipped()} == {"hallsta-verkstad.wixsite.com": "already_known",
                                                                 "karin-lindqvist.wixsite.com": "already_delivered"}
    assert memory.forget(store, "https://nordsmide.wixsite.com/kontakt") and not memory.forget(store, "wixsite.com")

    # the store erases by registered name: the sole trader's row goes, and no neighbour's does
    store.erase_person("Karin Lindqvist", "karin-lindqvist.wixsite.com")
    assert [row["company_key"] for row in memory.companies(store)] == ["hallsta-verkstad.wixsite.com"]
    assert {e.company_key for e in marks.history(store)} == {"hallsta-verkstad.wixsite.com", "nordsmide.wixsite.com", ""}


def test_an_erasure_keeps_the_employer_of_an_erased_person(store, settings):
    _remember(store, settings, "hallsta-verkstad.example", "Hallsta Verkstad AB", "won")
    store.erase_person(KARIN, "hallsta-verkstad.example")
    assert (_row(store, "hallsta-verkstad.example")["name"], _row(store, "hallsta-verkstad.example")["state"]) == (
        "Hallsta Verkstad AB", "customer")


# ── the API ─────────────────────────────────────────────────────────────────────────────────────


def test_the_api_lists_restores_and_snoozes(serve, settings):
    client = serve(hosted_config())
    owner = join(client, "karin@nordlys.example", "Nordlys AB")
    neighbour = join(client, "sven@dalarna-mekan.example", "Dalarna Mekan AB")
    first = owner.run_to("done", options={"n_leads": 4})
    leads = owner.get(f"/api/runs/{first}").json()["result"]["leads"]
    listed = owner.get("/api/memory").json()
    assert listed["enabled"] and {c["company_key"] for c in listed["companies"]} == {l["company"]["domain"] for l in leads}
    assert neighbour.get("/api/memory").json() == {"enabled": True, "companies": []}

    one, other = leads[0]["company"]["domain"], leads[1]["company"]["domain"]
    later = (date.today() + timedelta(days=60)).isoformat()
    assert neighbour.post("/api/memory/forget", json={"company_key": one}).status_code == 404
    assert neighbour.post("/api/memory/snooze", json={"company_key": one, "until": later}).status_code == 404
    assert owner.post("/api/memory/snooze", json={"company_key": one, "until": later}).json() == {"ok": True}
    assert owner.post("/api/memory/snooze", json={"company_key": one, "until": "2001-01-01"}).status_code == 422
    assert owner.post("/api/memory/snooze", json={"company_key": one, "until": "next week"}).status_code == 422
    lone = owner.request("POST", "/api/memory/forget", content=b'{"company_key": "\\ud800"}',
                         headers={**CSRF, "Content-Type": "application/json"})
    assert lone.status_code == 422
    assert owner.post("/api/memory/forget", json={"company_key": other}).json() == {"ok": True}
    now = {c["company_key"]: c for c in owner.get("/api/memory").json()["companies"]}
    assert other not in now and (now[one]["state"], now[one]["until"]) == ("snoozed", later)

    # another workspace's memory changes nothing in this one: its first run finds the same companies
    theirs = neighbour.run_to("done", options={"n_leads": 4})
    result = neighbour.get(f"/api/runs/{theirs}").json()["result"]
    assert result["gap_report"]["skipped_known"] == 0
    assert {l["company"]["domain"] for l in result["leads"]} == {l["company"]["domain"] for l in leads}
    assert client.post("/api/memory/forget", json={"company_key": one}, headers=CSRF).status_code == 401


def test_no_memory_route_is_public(serve):
    client = serve()
    paths = [route.path for route in client.app.routes if hasattr(route, "methods")]
    assert [p for p in paths if "memory" in p] == ["/api/memory", "/api/memory/forget", "/api/memory/snooze"]
    assert client.get("/api/memory").json() == {"enabled": True, "companies": []}      # local mode: this machine's own
    assert client.post("/api/runs", json={"website": SITE, "options": {"include_seen": "maybe"}},
                       headers=CSRF).status_code == 422


# ── which company is an erased person ────────────────────────────────────────

@pytest.mark.parametrize(("person", "company", "domain"), [
    ("Li", "Linde Gas AB", "lindegas.example"),
    ("Ek", "Ekman Smide AB", "ekman-smide.example"),
    ("Berg", "Berg Industri AB", "berg-industri.example"),
    ("Hall", "Hallsta Verkstad", "hallsta-verkstad.example"),
])
def test_a_short_name_makes_no_company_that_person(store, settings, person, company, domain):
    _remember(store, settings, domain, company)
    store.erase_person(person, domain)
    assert not memory.is_erased_find(store, company, domain) and _row(store, domain)


@pytest.mark.parametrize(("person", "company", "domain"), [
    ("Lindqvist", "Lindqvist AB", "smide.example"),
    ("Lindqvist", "Smide", "lindqvist.example"),
    ("Karin Lindqvist", "Karin Lindqvist Redovisning", "kl-redovisning.example"),
    ("Karin Lindqvist", "Karin Lindqvists Bygg", "klbygg.example"),
])
def test_a_sole_trader_named_after_the_person_stays_dropped(store, settings, person, company, domain):
    _remember(store, settings, domain, company)
    store.erase_person(person, domain)
    assert memory.is_erased_find(store, company, domain) and memory.companies(store) == []
