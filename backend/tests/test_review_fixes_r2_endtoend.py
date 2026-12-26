"""Found by using the engine end to end: what the seller chose after a run stopped holds in its continuation, a rule
never silently takes away what a run asks for, and nobody is counted as their own competitor. Offline, on the
synthetic web."""

from __future__ import annotations

import asyncio
import json

import pytest

from phiuto import marks, memory, rules
from phiuto.models import Company, Criterion, GoalSpec, RunOptions, RunResult
from tests.conftest import CSRF, SITE, await_status
from tests.test_continuation import LOCAL, Session, _reading, one_at_a_time  # noqa: F401 — a fixture
from tests.test_rules import MACHINERY, _activate_all, _lead, _mark, _marked, _too_big

HALLSTA = "hallsta-verkstad.example"


def _named(client, run_id: str) -> dict[str, dict]:
    run = client.get(f"/api/runs/{run_id}").json()
    return {lead["company"]["domain"]: lead for lead in run["result"]["leads"]}


def _upload(client, name: str, kind: str, text: str) -> str:
    put = client.put(f"/api/documents?name={name}&kind={kind}", content=text.encode(),
                     headers={**CSRF, "Content-Type": "application/octet-stream"})
    assert put.status_code == 201, put.text
    return put.json()["id"]


# ── 1 · a continuation keeps what the seller has excluded since ──────────────


def test_what_is_excluded_since_a_run_stopped_is_listed_and_neither_delivered_nor_read(serve, settings, monkeypatch):
    settings.company_concurrency = 1
    client = serve()
    _reading(monkeypatch, stop_after=6)
    old_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 8}}, headers=CSRF).json()["run_id"]
    await_status(client, old_id, "done")
    old = client.get(f"/api/runs/{old_id}").json()
    delivered = [lead["company"] for lead in old["result"]["leads"]]
    unread = [r for r in old["result"]["rejected"] if r["reason_code"] == "not_attempted"]
    assert len(delivered) >= 4 and len(unread) >= 3, "the run stopped with leads and with companies not read"
    listed, customer, saved = delivered[:3]             # on a do-not-contact list, a customers list, the saved default
    waiting, unwanted = unread[:2]                      # not read yet: a do-not-contact list, the saved default
    offered = old["continuation"]

    documents = [
        _upload(client, "do-not-contact.csv", "exclusions",
                f"company,website\n{listed['name']},{listed['domain']}\n{waiting['company_name']},{waiting['domain']}\n"),
        _upload(client, "customers.csv", "customers", f"company,website\n{customer['name']},{customer['domain']}\n"),
    ]
    patched = client.patch("/api/workspace", json={"profile": {"exclusions": [saved["name"], unwanted["company_name"]]}},
                           headers=CSRF)
    assert patched.status_code == 200, patched.text

    out = {listed["domain"], customer["domain"], saved["domain"]}
    offer = client.get(f"/api/runs/{old_id}").json()["continuation"]
    assert offer["leads"] == offered["leads"] - 3, "the offer counts what a continuation would carry"
    assert offer["candidates"] == offered["candidates"] - 2

    read = _reading(monkeypatch)
    started = client.post(f"/api/runs/{old_id}/continue", json={"budget_eur": 5}, headers=CSRF)
    assert started.status_code == 200, started.text
    new_id = started.json()["run_id"]
    await_status(client, new_id, "done")

    new = client.get(f"/api/runs/{new_id}").json()
    leads = _named(client, new_id)
    never = out | {waiting["domain"], unwanted["domain"]}
    assert not never & set(leads), "nothing excluded is delivered"
    assert not never & set(read), "nothing excluded is read, so nobody there is looked for"
    assert {lead["company"]["domain"] for lead in old["result"]["leads"][3:]} <= set(leads), "the others are carried"
    said = {r["domain"]: r for r in new["result"]["rejected"]}
    assert {said[domain]["reason_code"] for domain in never} == {"excluded_by_seller"}
    assert all(said[domain]["carried"] for domain in out)
    # deleting one of the lists later must take its names out of this run too
    assert set(documents) <= set(new["extras"]["document_ids"])


async def _stopped(settings, monkeypatch) -> tuple[Session, str, RunResult]:
    s = Session(settings)
    _reading(monkeypatch, stop_after=4)
    old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
    _run, old = await s.finish(old_id)
    _reading(monkeypatch)
    assert HALLSTA in {lead.company.domain for lead in old.leads}
    return s, old_id, old


def test_a_rule_switched_on_since_turns_a_carried_company_away(one_at_a_time, monkeypatch):
    async def body():
        s, old_id, _old = await _stopped(one_at_a_time, monkeypatch)
        _too_big(s.store, one_at_a_time)            # Hallsta states 180 employees
        _activate_all(s.store)
        _run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()

        assert HALLSTA not in {lead.company.domain for lead in new.leads}
        (turned,) = [r for r in new.rejected if r.domain == HALLSTA]
        assert (turned.stage, turned.carried) == ("rule", True)
        assert "Skipped because of your rule." in turned.reason

    asyncio.run(body())


def test_a_job_title_rule_switched_on_since_holds_for_a_carried_contact(one_at_a_time, monkeypatch):
    async def body():
        s, old_id, old = await _stopped(one_at_a_time, monkeypatch)
        before = {lead.company.domain: lead for lead in old.leads}
        title = before[HALLSTA].person.title
        alone = next(lead for lead in old.leads
                     if lead.person and lead.person.title == title and not lead.buying_group)
        _marked(s.store, one_at_a_time, "seen", [_lead(n, title=title) for n in (1, 2, 3)], "wrong_person")
        _activate_all(s.store)
        _run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()

        after = {lead.company.domain: lead for lead in new.leads}
        swapped = after[HALLSTA]
        assert swapped.carried and swapped.person.title != title
        assert before[HALLSTA].person.name in [p.name for p in swapped.buying_group], "nobody is hidden"
        assert any("Your rule puts" in note for note in swapped.why_not)
        assert any(swapped.person.name in line for line in swapped.why)
        assert not any(line.startswith(before[HALLSTA].person.name) for line in swapped.why)
        assert swapped.approach is not None and swapped.approach != before[HALLSTA].approach, "written again"
        kept = after[alone.company.domain]
        assert kept.person.name == alone.person.name
        assert [note for note in kept.why_not if "Your rule puts a colleague before" in note] != []

    asyncio.run(body())


def test_a_company_restored_since_a_run_stopped_is_read_again_and_a_dismissed_one_is_not(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        dismissed = [_lead(1, domain=HALLSTA, name="Hallsta Verkstad AB"),
                     _lead(2, domain="varmland-stal.example", name="Värmland Stål AB")]
        _marked(s.store, one_at_a_time, "seen", dismissed, "skip")
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        passed_over = {r.domain for r in old.rejected if r.stage == "memory"}
        assert passed_over == {HALLSTA, "varmland-stal.example"}

        assert memory.forget(s.store, HALLSTA)                      # "Restore" on Known companies
        offer = s.runs.continuation_offer(LOCAL, s.store.get_run(old_id))
        unread = {r.domain for r in old.rejected if r.reason_code == "not_attempted"}
        read = _reading(monkeypatch)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()

        assert HALLSTA in read and HALLSTA in {lead.company.domain for lead in new.leads}
        assert offer["candidates"] == len(unread) + 1
        assert "varmland-stal.example" not in read
        assert [(r.domain, r.stage) for r in new.rejected
                if r.domain in passed_over] == [("varmland-stal.example", "memory")]

    asyncio.run(body())


def test_a_company_erased_since_a_run_passed_it_over_does_not_count_as_restored(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _marked(s.store, one_at_a_time, "seen", [_lead(1, domain=HALLSTA, name="Hallsta Verkstad AB")], "skip")
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        assert HALLSTA in {r.domain for r in old.rejected if r.stage == "memory"}

        s.store.erase_person("Hallsta Verkstad AB", HALLSTA)       # a business that trades under a person's name
        offer = s.runs.continuation_offer(LOCAL, s.store.get_run(old_id))
        unread = {r.domain for r in old.rejected if r.reason_code == "not_attempted"}
        read = _reading(monkeypatch)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()

        assert offer["candidates"] == len(unread)
        assert HALLSTA not in read and HALLSTA not in {lead.company.domain for lead in new.leads}

    asyncio.run(body())


# ── 2 · a rule and what a run asks for ───────────────────────────────────────


def _asking(store, run_id: str, leads: list[dict], *criteria: tuple[str, str, str]) -> None:
    """A finished run whose goal asked for ``criteria``: ``(id, text, status)``."""
    store.create_run(run_id, "https://nordlys.example", {})
    store.update_run(run_id, status="done", result_json={"leads": leads}, goal_json={
        "geographies": ["Sweden"], "criteria": [{"id": i, "text": text, "status": status, "kind": "hard"}
                                                for i, text, status in criteria]})


SECTORS = "Operates in one of these sectors: "


@pytest.mark.parametrize("asked, proposed", [
    (f"{SECTORS}{MACHINERY}", False),
    (f"{SECTORS}Food, {MACHINERY.lower()}, Forestry", False),
    (f"{SECTORS}Food, Forestry", True),
    (f"{SECTORS}Repair and {MACHINERY}", True),
], ids=["the only sector", "one of several", "not asked for", "other words that hold it"])
def test_no_rule_skips_a_sector_the_run_asked_for(store, settings, asked, proposed):
    leads = [_lead(n) for n in (1, 2, 3)]
    _asking(store, "r1", leads, ("C-sector", asked, "inferred"))
    _mark(store, settings, "r1", leads, "bad_fit", "wrong_sector")

    assert bool(rules.listed(store)) is proposed


@pytest.mark.parametrize("asked, status, reason, employees, proposed", [
    ("10–49", "stated", "too_big", "20", False),
    ("10–49", "stated", "too_small", "20", False),
    ("50+", "stated", "too_big", "120", False),
    ("10–249", "stated", "too_small", "20", True),
    ("10–249", "stated", "too_big", "120", True),
    ("50+", "stated", "too_small", "120", True),
    ("10–49", "inferred", "too_big", "20", True),
], ids=["all too big", "all too small", "all of an open band", "room above", "room below", "room above an open band",
        "a guess the mark corrects"])
def test_no_size_rule_takes_every_size_the_seller_asked_for(store, settings, asked, status, reason, employees,
                                                            proposed):
    leads = [_lead(n, employees=employees) for n in (1, 2, 3)]
    _asking(store, "r1", leads, ("C-size", f"Has roughly {asked} employees", status))
    _mark(store, settings, "r1", leads, "bad_fit", reason)

    assert bool(rules.listed(store)) is proposed


def test_a_search_no_longer_on_file_proposes_no_sector_or_size_rule(store, settings):
    leads = [_lead(n) for n in (1, 2, 3)]
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", status="done", result_json={"leads": leads})
    _mark(store, settings, "r1", leads, "bad_fit", "wrong_sector")

    assert rules.listed(store) == []


def test_marking_a_runs_leads_the_wrong_sector_proposes_no_rule_against_its_target(run_engine, store, settings):
    run, result = run_engine(n_leads=5)
    for lead in result.leads:
        marks.record(store, settings, run["id"], lead.id, "bad_fit", reason="wrong_sector")

    assert {lead.company.sector for lead in result.leads} == {"Manufacturing"}
    assert rules.listed(store) == []


def test_a_rule_that_is_on_says_when_it_takes_away_what_the_run_asks_for(run_engine, store, settings):
    marked = [_lead(n, sector="Manufacturing") for n in (4, 5, 6)]       # other companies than the next marks
    _marked(store, settings, "r1", marked, "bad_fit", "wrong_sector")       # an older search that asked for no sector
    _too_big(store, settings)                                               # the run asks for 50–500 employees
    _activate_all(store)

    run, _result = run_engine(n_leads=5, include_seen=True)

    said = run["goal"]["assumptions"]
    assert any("Skip a company in the sector Manufacturing." in a and "a sector this run asks for" in a for a in said)
    assert any("50 or more employees" in a and "every company size this run asks for" in a for a in said)


# ── 3 · nobody is their own competitor ───────────────────────────────────────


def _rivals_named(result: RunResult, domain: str) -> tuple[list[str], list[str]]:
    lead = next(lead for lead in result.leads if lead.company.domain == domain)
    return ([view.competitor for view in lead.competitor_view],
            [signal.summary for signal in lead.signals if signal.type == "competitor_footprint"])


def test_a_company_switched_on_as_a_competitor_under_another_name_is_not_said_to_use_itself(run_engine, store):
    # the rule knows them by their address; their own name is not the rule's, so nothing leaves them out by name
    store.write("INSERT INTO rules(kind,ident,value_json,state,source_mark_ids,created_at,preview_json) "
                "VALUES('competitor',?,?,'active','[]','2026-01-01','{}')",
                (HALLSTA, json.dumps({"domain": HALLSTA, "name": "Gruppen Nord"})))

    run, result = run_engine(n_leads=3)

    assert "Gruppen Nord" in run["goal"]["competitors"], "it stays a competitor everywhere else"
    views, signals = _rivals_named(result, HALLSTA)
    assert "Gruppen Nord" not in views and "Reportly" in views
    assert not any("Gruppen Nord" in said for said in signals)


def test_a_competitor_the_seller_typed_is_left_out_like_one_the_site_names(run_engine):
    run, result = run_engine(n_leads=3, competitors=["Hallsta Verkstad"])

    assert "Hallsta Verkstad" in run["goal"]["exclusions"] and "Reportly" in run["goal"]["exclusions"]
    assert result.leads and HALLSTA not in {lead.company.domain for lead in result.leads}


def test_a_competitor_is_known_by_its_address_under_whatever_name():
    rule = rules.Rule(1, "competitor", "acme.example", {"domain": "acme.example", "name": "Acme Group"}, "active", [],
                      "", "", {})
    goal = GoalSpec(statement="s", n_leads=1, geographies=["Sweden"], persona=[], criteria=[
        Criterion(id="C-geo", text="Sweden")], competitors=["Acme Group", "Other AB", "third.example"])
    applied = rules.Applied([rule])

    def rivals(name: str, domain: str) -> list[str]:
        company = Company(id="x", name=name, domain=domain, website=f"https://{domain}/")
        return applied.rivals(goal, company).competitors

    assert rivals("Acme Nordic Trading", "acme.example") == ["Other AB", "third.example"]
    assert rivals("Other", "other.example") == ["Acme Group", "third.example"]
    assert rivals("Third AB", "third.example") == ["Acme Group", "Other AB"]
    assert rivals("Unrelated AB", "unrelated.example") == goal.competitors
