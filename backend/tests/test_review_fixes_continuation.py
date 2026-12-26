"""Continuing a stopped run: what is carried, what is read again and what is counted; the workspace's ceilings around a
PDF read outside a run; and the lines the criteria matrix lays verdicts under. Offline, on the synthetic web."""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import phiuto.engine as engine_module
from phiuto import continuation, gleif, history, marks, matrix, memory, rules, sourceyield
from phiuto.control import reserve_workspace_spend
from phiuto.documents import DocTranscriptOut, PageTextOut
from phiuto.llm import FAST_MODELS, LLMUnavailable, Meter
from phiuto.models import Criterion, Evidence, GoalSpec, Lead, RunOptions, now_iso
from phiuto.research import CompanyPage
from tests.conftest import SITE, hosted_config, join
from tests.test_api_hosted import KARIN, PDF, upload
from tests.test_continuation import (FLAKY, LOCAL, Session, _domains, _failing, _reading,  # noqa: F401 — a fixture
                                     one_at_a_time)
from tests.test_criteria_matrix import lead, turned_away
from tests.test_gleif import PARENT, SISTER_A, SISTER_B
from tests.test_rules import _activate_all, _too_big

# ── a PDF read outside a run counts against the workspace's ceilings ─────────


def _reader(asked: list, *, look=None, entered: threading.Event | None = None, release: threading.Event | None = None,
            fails: bool = False):
    """A model that reads one page out of any PDF, at a cost. ``look``: what to note while the call is being made."""

    class Reader:
        def __init__(self, settings, budget_eur: float) -> None:
            self.meter = Meter(budget_eur=budget_eur, settings=settings)

        async def aclose(self) -> None:
            pass

        async def structured(self, seam, system, user, schema, **_):
            self.meter.add(seam, FAST_MODELS[0], 100_000, 1_000)
            asked.append((self.meter.total_eur, look() if look else None))
            if entered is not None:
                entered.set()
                await asyncio.to_thread(release.wait, 5)
            if fails:
                raise LLMUnavailable("the service did not answer")
            return DocTranscriptOut(pages=[PageTextOut(number=1, text="Nordlys AB sells reporting software.")],
                                    complete=True, note="")

    return Reader


def _ledger(client, workspace_id: str) -> list[tuple[str, float, int]]:
    store = client.app.state.workspaces.store_for(workspace_id)
    return [(r["run_id"], r["cost_eur"], r["settled"])
            for r in store.rows("SELECT run_id,cost_eur,settled FROM workspace_spend ORDER BY rowid")]


def test_a_pdf_is_not_read_when_the_ceiling_has_no_room_for_it(serve, settings):
    settings.day_eur = 1.0
    asked: list = []
    client = serve(hosted_config(), llm_factory=_reader(asked))
    karin = join(client, KARIN)
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    reserve_workspace_spend(store, "spentalready", 0.6, datetime.now(timezone.utc))
    doc = upload(karin, "one.pdf", PDF).json()

    refused = karin.post(f"/api/documents/{doc['id']}/transcribe")

    assert (refused.status_code, refused.json().get("code")) == (429, "spend_ceiling"), refused.text
    assert int(refused.headers["retry-after"]) > 0 and not asked, "nothing was bought"
    assert store.get_document(doc["id"])["status"] == "needs_transcription"
    assert (client.app.state.workspaces.uploads_dir(karin.workspace_id) / doc["sha256"]).is_file()
    assert [row[0] for row in _ledger(client, karin.workspace_id)] == ["spentalready"]


@pytest.mark.parametrize("fails", [False, True], ids=["read", "the service fails"])
def test_a_pdf_reading_is_held_at_its_whole_ceiling_and_settled_at_what_it_cost(serve, settings, fails):
    asked: list = []
    holder: dict = {}
    client = serve(hosted_config(), llm_factory=_reader(asked, look=lambda: _ledger(client, holder["ws"]), fails=fails))
    karin = join(client, KARIN)
    holder["ws"] = karin.workspace_id
    doc = upload(karin, "one.pdf", PDF).json()

    read = karin.post(f"/api/documents/{doc['id']}/transcribe")

    assert read.status_code == (502 if fails else 200), read.text
    (cost, during), = asked
    assert cost > 0 and len(during) == 1 and during[0][0].startswith(f"doc:{doc['id']}:")
    assert during[0][1:] == (0.5, 0), "a process that dies mid-call leaves the whole amount counted"
    assert [row[1:] for row in _ledger(client, karin.workspace_id)] == [(cost, 1)]
    assert karin.get("/api/spend").json()["day_eur"] == round(cost, 4)


def test_two_pdfs_at_once_cannot_both_take_the_last_of_a_ceiling(serve, settings):
    settings.month_eur = 0.9
    entered, release = threading.Event(), threading.Event()
    asked: list = []
    client = serve(hosted_config(), llm_factory=_reader(asked, entered=entered, release=release))
    karin = join(client, KARIN)
    first = upload(karin, "one.pdf", PDF).json()
    second = upload(karin, "two.pdf", PDF + b"%second\n").json()

    with ThreadPoolExecutor(1) as pool:
        running = pool.submit(karin.post, f"/api/documents/{first['id']}/transcribe")
        try:
            assert entered.wait(30)
            refused = karin.post(f"/api/documents/{second['id']}/transcribe")
        finally:
            release.set()
        assert running.result(30).status_code == 200

    assert (refused.status_code, refused.json().get("code")) == (429, "spend_ceiling"), refused.text
    assert len(asked) == 1


# ── the criteria matrix lays a verdict under the line it was asked ───────────


def test_a_verdict_is_shown_only_under_the_line_it_was_asked():
    """Criterion ids are positions, and a continuation compiles its goal again: a rule switched on since, or an edit at
    the plan pause, puts another line under an old id."""
    asked = lead("a", d1="pass")
    glass = Criterion(id="C-d1", kind="hard", text="Is NOT this kind of company: makes glass")
    moved = Criterion(id="C-d2", kind="hard", text=asked.criteria[0].text)

    funnel = matrix.criteria_funnel([glass, moved], [asked], [])
    table = matrix.grid({"leads": [asked.model_dump()]}, {"criteria": [glass.model_dump(), moved.model_dump()]})

    assert [(step.criterion_id, step.passed) for step in funnel] == [("C-d1", 0), ("C-d2", 1)]
    assert [cell and cell["verdict"] for cell in table["rows"][0]["cells"]] == [None, "pass"]


# ── what a continuation reads again, and what it does not ────────────────────


@pytest.mark.parametrize("rule_still_on", [False, True], ids=["switched off since", "still on"])
def test_a_company_a_rule_turned_away_is_asked_of_the_rules_as_they_are_now(one_at_a_time, monkeypatch, rule_still_on):
    async def body():
        s = Session(one_at_a_time)
        _too_big(s.store, one_at_a_time)
        _activate_all(s.store)
        _reading(monkeypatch, stop_after=5)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        ruled = {r.domain for r in old.rejected if r.stage == "rule"}
        assert ruled, "the rule turned somebody away"
        if not rule_still_on:
            for rule in rules.listed(s.store):
                rules.decide(s.store, rule.id, "retire")
        read = _reading(monkeypatch)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        by_rule = {r.domain for r in new.rejected if r.stage == "rule"}
        assert not [r for r in new.rejected if r.carried and r.stage == "rule"]
        if rule_still_on:
            assert ruled <= by_rule
        else:
            assert ruled <= set(read) and not by_rule

    asyncio.run(body())


@pytest.mark.parametrize("stage", ["standing", "ai_preference"])
def test_what_will_not_be_read_again_is_carried_not_queued(store, stage):
    """A standing scout's run lists what an earlier run of the scout had turned away as not attempted."""
    entry = {"company_name": "Exempel Stand AB", "domain": "stand.example", "reason_code": "not_attempted",
             "stage": stage, "reason": "An earlier run of this scout turned it away."}
    store.create_run("old", "https://nordlys.example", {})
    store.update_run("old", status="done", model_json={}, goal_json={}, plan_json={}, result_json={"rejected": [entry]})
    store.create_run("new", "https://nordlys.example", {})

    assert continuation.unfinished(store, store.get_run("old")) == []
    continuation.carry(store, "old", "new")

    assert [r["domain"] for r in store.get_run("new")["result"]["rejected"]] == ["stand.example"]
    assert not store.rows("SELECT 1 FROM run_candidates WHERE run_id='new'")


async def _at_the_plan_pause(session: Session, run_id: str) -> None:
    for _ in range(3000):
        run = session.store.get_run(run_id)
        if run["status"] == "awaiting_user" and run["stage"] == "plan":
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the run never stopped at its plan")


@pytest.mark.parametrize("when", ["before continuing", "at the plan pause"])
def test_a_company_marked_or_snoozed_since_is_not_delivered_again(one_at_a_time, monkeypatch, when):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        customer, later, *_ = [found for found in old.leads if found.person]
        gone = {customer.company.domain, later.company.domain}

        def seller_says() -> None:
            marks.record(s.store, one_at_a_time, old_id, customer.id, "bad_fit", reason="already_customer")
            assert memory.snooze(s.store, later.company.domain, datetime.now(timezone.utc).date() + timedelta(days=30))

        _reading(monkeypatch)
        if when == "before continuing":
            seller_says()
            offer = s.runs.continuation_offer(LOCAL, s.store.get_run(old_id))
            assert offer["leads"] == len(old.leads) - 2
            new_id = s.runs.continue_run(LOCAL, old_id)
        else:
            new_id = s.runs.continue_run(LOCAL, old_id, review=True)
            await _at_the_plan_pause(s, new_id)
            seller_says()
            assert s.runs.approve(LOCAL, new_id, "plan", {})
        _new_run, new = await s.finish(new_id)
        await s.runs.shutdown()

        assert not gone & _domains(new)
        listed = {r.domain: r for r in new.rejected if r.stage == "memory" and r.domain in gone}
        assert set(listed) == gone and all(r.carried for r in listed.values())
        assert listed[customer.company.domain].reason == "You marked this company as a customer."
        assert _domains(old) - gone <= _domains(new), "a company only delivered is still carried"

    asyncio.run(body())


def test_a_run_that_asks_to_see_known_companies_carries_the_marked_ones_too(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8, include_seen=True))
        _run, old = await s.finish(old_id)
        marks.record(s.store, one_at_a_time, old_id, old.leads[0].id, "bad_fit", reason="already_customer")
        _reading(monkeypatch)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        assert _domains(old) <= _domains(new, carried=True)

    asyncio.run(body())


# ── what a continuation's report holds ───────────────────────────────────────


def test_the_company_pages_study_of_a_continuation_lists_the_carried_pages_too(one_at_a_time, monkeypatch):
    async def page(ctx, company):
        url = f"https://www.linkedin.com/company/{company.domain.split('.')[0]}"
        return CompanyPage(evidence=Evidence(url=url, quote=company.name, fetched_at=now_iso()), title=company.name), 1

    monkeypatch.setattr(engine_module, "linkedin_company_page", page)

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=5)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        _reading(monkeypatch)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        before, after = old.studies["linkedin"], new.studies["linkedin"]
        listed = {item.url: item.title for item in after.top}
        assert before.top and {item.url: item.title for item in before.top}.items() <= listed.items()
        assert set(listed) == {found.url for lead_ in new.leads for found in lead_.company.profiles}
        assert after.n_hits == len(listed) > before.n_hits and after.n_queries > before.n_queries

    asyncio.run(body())


def _from_a_register(monkeypatch) -> None:
    """Every company discovery returns reads as a free register's."""
    real = engine_module.Discovery.wave

    async def wave(self, *args, **kwargs):
        found = await real(self, *args, **kwargs)
        for company in found:
            company.source_name = "Bolagsverket"
        return found

    monkeypatch.setattr(engine_module.Discovery, "wave", wave)


def test_the_carried_leads_are_among_the_candidates_of_their_source(one_at_a_time, monkeypatch):
    _from_a_register(monkeypatch)

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=5)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        await s.finish(old_id)
        _reading(monkeypatch)
        _new_run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        rows = new.gap_report.source_yield
        candidates = sourceyield.candidates_in(rows)
        assert rows and all(candidates[row.label] >= row.count for row in rows), [(r.label, r.note) for r in rows]

    asyncio.run(body())


def test_a_company_read_a_second_time_is_one_candidate_of_its_source(run_engine, one_at_a_time, monkeypatch):
    _from_a_register(monkeypatch)
    _run, clean = run_engine(n_leads=10)
    read = _failing(monkeypatch, FLAKY, TimeoutError)
    _run, retried = run_engine(n_leads=10, include_seen=True)

    assert read.count(FLAKY) == 2
    assert sourceyield.candidates_in(retried.gap_report.source_yield) == sourceyield.candidates_in(
        clean.gap_report.source_yield)


def _cancelling(monkeypatch, session: Session, run: dict, after: int) -> list[str]:
    """The seller presses Cancel on ``run["id"]`` when ``after`` companies have been read."""
    read: list[str] = []
    real = engine_module.assess_company

    async def assess(ctx, goal, model, company, excl):
        if len(read) >= after and ctx.run_id == run["id"]:
            session.runs._live[run["id"]].engine.cancel(run["id"])
            await asyncio.sleep(1)
        read.append(company.domain)
        return await real(ctx, goal, model, company, excl)

    monkeypatch.setattr(engine_module, "assess_company", assess)
    return read


def test_the_continuation_of_a_cancelled_run_still_counts_every_site_that_was_read(one_at_a_time, monkeypatch):
    """A cancelled run writes no funnel, so what its sites count rested on was only in memory."""
    def sites(result) -> int:
        return next(step.count for step in result.gap_report.funnel if step.label == "Usable website")

    async def body():
        s = Session(one_at_a_time)
        _r, whole = await s.finish(s.runs.start(LOCAL, SITE, RunOptions(n_leads=12)))
        run: dict = {}
        read = _cancelling(monkeypatch, s, run, after=7)      # by both runs
        run["id"] = s.runs.start(LOCAL, SITE, RunOptions(n_leads=12, include_seen=True))
        await s.runs.wait(run["id"])
        assert s.store.get_run(run["id"])["status"] == "cancelled"
        _r, new = await s.finish(s.runs.continue_run(LOCAL, run["id"]))
        await s.runs.shutdown()
        # every site but the dead one; offline a search is answered by its turn, so the continuation, which asks no
        # question again, does not come to all of the whole run's companies
        assert sites(new) == len(set(read) - {"dead-site.example"})
        assert sites(whole) >= sites(new) > len(new.leads)

    asyncio.run(body())


def test_what_is_left_of_a_run_is_counted_from_the_ceilings_it_was_given(one_at_a_time, monkeypatch):
    async def body():
        one_at_a_time.budget_eur, one_at_a_time.max_minutes = 2.0, 10.0
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        run, _old = await s.finish(s.runs.start(LOCAL, SITE, RunOptions(n_leads=8)))      # no ceiling stated
        one_at_a_time.budget_eur, one_at_a_time.max_minutes = 20.0, 60.0                   # the operator edits .env
        offer = s.runs.continuation_offer(LOCAL, run)
        await s.runs.shutdown()
        assert (run["options"]["budget_eur"], run["options"]["max_minutes"]) == (2.0, 10.0)
        assert offer["budget_eur"] <= 2.0 and offer["max_minutes"] <= 10.0

    asyncio.run(body())


def _registers_count(monkeypatch, total: int) -> None:
    monkeypatch.setattr(engine_module.Discovery, "coverage", lambda self: (["SE"], []))
    real = engine_module.Discovery.prepare

    async def prepare(self, *args, **kwargs):
        done = await real(self, *args, **kwargs)
        self.register_total = total
        return done

    monkeypatch.setattr(engine_module.Discovery, "prepare", prepare)


def test_a_continuation_keeps_the_count_of_the_open_registers(one_at_a_time, monkeypatch):
    """Also through a continuation cancelled before it wrote anything of its own."""
    _registers_count(monkeypatch, 500)

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=5)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        assert old.gap_report.market_estimate.register_count == 500
        _reading(monkeypatch)
        middle = s.runs.continue_run(LOCAL, old_id, review=True)
        await _at_the_plan_pause(s, middle)
        assert s.runs.cancel(LOCAL, middle)
        await s.runs.wait(middle)
        _last_run, last = await s.finish(s.runs.continue_run(LOCAL, middle))
        await s.runs.shutdown()
        found = last.gap_report.market_estimate
        assert found and (found.register_count, found.countries) == (500, ["SE"])
        assert found.assessed >= old.gap_report.market_estimate.assessed

    asyncio.run(body())


def test_a_carried_company_and_a_sister_read_now_are_still_one_lead():
    def record(lei: str, name: str) -> gleif.LeiRecord:
        return gleif.LeiRecord(lei=lei, legal_name=name, country="SE", registered_as="", status="ISSUED")

    parent = record(PARENT, "Exempel Koncern AB")

    def group(company_id: str, lei: str) -> gleif.GroupResult:
        return gleif.GroupResult(company_id=company_id, record=record(lei, f"{company_id} AB"), parent=parent,
                                 parent_basis="reported")

    carried, found = lead("alfa"), lead("beta")
    carried.extra_facts = {"group": {**group("alfa", SISTER_A).fact(), "merged": 1}}
    found.extra_facts = {"group": group("beta", SISTER_B).fact()}
    state = engine_module._FindState(goal=GoalSpec(statement="find", n_leads=2, criteria=[]),
                                     model=SimpleNamespace(seller_name="Nordlys"), rejected=[])

    continuation.Resume(continues="old", model=None, plan=None, leads=[carried]).seed(state)
    state.leads.append(found)
    state.groups["beta"] = group("beta", SISTER_B)
    kept: list[Lead] = engine_module.Engine._roll_up_groups(SimpleNamespace(known_names=set()), state, state.leads)

    assert [one.company.domain for one in kept] == ["alfa.example"]
    assert [(r.domain, r.reason_code, r.stage) for r in state.rejected] == [("beta.example", "duplicate", "group")]
    assert kept[0].extra_facts["group"]["merged"] == 2, "beside the one the stopped run had merged into it"


def test_a_mark_on_a_carried_lead_counts_against_the_source_that_found_it(one_at_a_time, monkeypatch):
    """Two continuations on: the lead the seller marks carries an id its finding run never had."""

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=12))
        _run, old = await s.finish(old_id)
        _reading(monkeypatch, stop_after=2)
        middle = s.runs.continue_run(LOCAL, old_id)
        await s.finish(middle)
        _reading(monkeypatch)
        last = s.runs.continue_run(LOCAL, middle)
        _last_run, new = await s.finish(last)
        marked = next(one for one in new.leads if one.person and one.company.domain in _domains(old))

        now = datetime.now(timezone.utc) + timedelta(seconds=1)     # one instant for both readings: age is weighed

        def counted() -> float:
            return sum(history.source_history(s.store, one_at_a_time, SITE, {"SE"}, multiplier=4, now=now).counted.values())

        before = counted()
        marks.record(s.store, one_at_a_time, last, marked.id, "bad_fit", reason="wrong_sector")
        assert counted() < before - 0.4, "one company fewer for the source that found it"
        await s.runs.shutdown()

    asyncio.run(body())


@pytest.mark.parametrize("max_waves, nothing_found, waves", [(1, False, [2]), (3, True, [2, 3])],
                         ids=["one wave allowed", "the first search finds nobody"])
def test_reading_what_the_stopped_run_held_is_no_search_wave(one_at_a_time, monkeypatch, max_waves, nothing_found,
                                                             waves):
    one_at_a_time.max_waves = max_waves

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=12))
        await s.finish(old_id)
        _reading(monkeypatch)
        searched: list[int] = []
        real = engine_module.Discovery.wave

        async def wave(self, number, *args, **kwargs):
            searched.append(number)
            return [] if nothing_found else await real(self, number, *args, **kwargs)

        monkeypatch.setattr(engine_module.Discovery, "wave", wave)
        await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        assert searched == waves

    asyncio.run(body())
