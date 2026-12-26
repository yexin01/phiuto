"""Learned rules (``phiuto/rules.py``) and run history (``phiuto/history.py``): a rule turns away no more than the seller
meant, and what history reads is what happened. Every company here is invented, on ``.example``."""

from __future__ import annotations

import asyncio

import pytest

from phiuto import engine, history, marks, rules
from phiuto.adaptive import Ledger
from phiuto.discover import Discovery
from phiuto.llm import CostLine
from phiuto.models import BuyingRole, Company, GoalSpec, Person, Plan, PlanPreview, Rejected, RunOptions
from tests.conftest import SITE
from tests.test_history import _obs, _rows
from tests.test_rules import _activate_all, _lead, _marked, _proposals, _too_big

SKIP_SWEDEN = "Skip a company based in Sweden."


# ── a country is turned away only where the marks say the country ────────────


@pytest.mark.parametrize("geographies", [
    ("Stockholm region",), ("Gothenburg area",), ("Northern Europe",), ("Stockholm, Sweden",), (),
    ("Stockholm region", "Norway"),         # one place the table cannot read may lie in Sweden
    ("Stockholm", "Norway"),                # only a part of Sweden was searched: "wrong geography" means the wrong part
])
def test_no_country_rule_from_a_search_that_may_have_been_inside_the_country(store, settings, geographies):
    _marked(store, settings, "r1", [_lead(n) for n in (1, 2, 3)], "bad_fit", "wrong_geo", geographies=geographies)
    assert rules.listed(store) == []


def test_a_swept_goal_does_not_read_as_a_run_that_searched_nothing(store, settings):
    leads = [_lead(n) for n in (1, 2, 3)]
    _marked(store, settings, "r1", leads, "bad_fit", "wrong_geo", geographies=("Sweden",))
    store.write("UPDATE runs SET created_at='2020-01-01T00:00:00+00:00'")
    store.sweep(payload_days=2, result_days=180)
    assert store.get_run("r1")["goal"] is None and marks.current(store)        # the marks outlive the goal

    rules.propose(store, settings)

    assert rules.listed(store) == []


def test_only_marks_that_speak_against_the_country_count_toward_a_rule(store, settings):
    _marked(store, settings, "r1", [_lead(1), _lead(2)], "bad_fit", "wrong_geo")             # Sweden and Norway
    _marked(store, settings, "r2", [_lead(3)], "bad_fit", "wrong_geo", geographies=("Sweden",))
    assert rules.listed(store) == []

    _marked(store, settings, "r3", [_lead(4)], "bad_fit", "wrong_geo", geographies=("Norway",))

    rule = _proposals(store)[SKIP_SWEDEN]
    assert [e["company"] for e in rules.view(store)[0]["evidence"]] == ["co1.example", "co2.example", "co4.example"]
    assert len(rule.source_mark_ids) == 3


def test_a_lookalike_search_does_not_widen_a_town_to_its_whole_country():
    rule = rules.Rule(1, "lookalike_seed", "food", {"sector": "Food", "size_band": "", "country": "SE"}, "active", [],
                      "", "", {})
    goal = GoalSpec(statement="s", n_leads=1, geographies=["Stockholm"], criteria=[], persona=[])
    assert rules.Applied([rule]).angles(goal)[0].startswith("Companies in Stockholm, sector Food,")


# ── an existing customer is what a rule would cost ───────────────────────────


def test_the_preview_names_an_existing_customer_as_one_the_rule_would_cost(store, settings):
    _marked(store, settings, "r0", [_lead(n) for n in (1, 2)], "bad_fit", "already_customer")
    _marked(store, settings, "r1", [_lead(n) for n in (7, 8, 9)], "bad_fit", "too_big")

    preview = _proposals(store)["Skip a company with 50 or more employees."].preview

    assert (preview["affected"], preview["marked_bad_count"], preview["marked_good_count"]) == (5, 3, 2)
    assert preview["marked_good"][0] == {"company": "co1.example", "mark": "already_customer"}
    assert preview["judged"] == 5
    # as many customers of that size as marks against it: the rule is not offered at all
    _marked(store, settings, "r2", [_lead(3)], "bad_fit", "already_customer")
    assert _proposals(store) == {}


# ── what a rule turned away is no fault of ours ──────────────────────────────


def test_a_run_a_rule_turned_most_companies_away_from_does_not_end_as_our_own_failure(run_engine, store, settings,
                                                                                      monkeypatch):
    _too_big(store, settings)
    _activate_all(store)
    line = rules.NOT_FOR_TEXT + rules.listed(store)[0].phrase
    seen: list[str] = []

    async def assess(ctx, goal, model, company, excl):
        seen.append(company.domain)
        if len(seen) <= 2:                                                          # two sites that do not answer
            return Rejected(company_name=company.name, domain=company.domain, reason_code="unresolvable_entity",
                            stage="fetch_failed", reason="The site could not be reached.")
        return Rejected(company_name=company.name, domain=company.domain, reason_code="failed_hard_criterion",
                        stage="criteria", reason=f"{line} — their site says they have 120 staff.")

    monkeypatch.setattr(engine, "assess_company", assess)
    _run, result = run_engine(n_leads=6, include_seen=True)

    stages = [r.stage for r in result.rejected]
    assert stages.count("fetch_failed") == 2 < stages.count("rule")
    assert result.gap_report.termination != "error"
    assert "failed on our side" not in result.gap_report.narrative


# ── a title the seller asks for on this run ──────────────────────────────────


def _person(ident: str, title: str, relation: str) -> Person:
    return Person(id=ident, name=f"Testperson{ident} Exempel", title=title, relation=relation, evidence=[])


def test_a_title_rule_does_not_demote_the_title_the_seller_asked_for_on_this_run():
    rule = rules.Rule(1, "persona_title", "i", {"title": "Head of Procurement"}, "active", [], "", "", {})
    goal = GoalSpec(statement="x", n_leads=3, geographies=["Sweden"], criteria=[],
                    persona=[BuyingRole(function="Procurement", titles=["Head of Procurement"])])
    applied = rules.Applied([rule])
    applied.settle(goal, RunOptions(persona_titles=["Head of Procurement"]))
    asked, assistant = _person("a", "Head of Procurement", "decision_maker"), _person("b", "Assistant", "influencer")

    for held in (asked, _person("c", "Group Head of Procurement", "decision_maker")):
        owner, group, note = applied.prefer_owner(held, [assistant])
        assert (owner, group, note) == (held, [assistant], "")
    assert goal.persona[0].titles == ["Head of Procurement"]
    assert "You asked for that title on this run" in goal.assumptions[-1]

    applied.settle(goal, RunOptions())                  # a run that does not ask for it: the rule applies as before
    assert applied.prefer_owner(asked, [assistant])[0] == assistant


# ── the facts as they are written ────────────────────────────────────────────


@pytest.mark.parametrize("employees, band", [
    ("2k+", ""), ("1.5k", ""), ("1,5k", ""), ("10K employees", ""), ("1-5k", ""), ("about 2 thousand", ""),
    ("3 tusen", ""), ("1.5 million", ""),                       # not read: no rule acts on what it cannot read
    ("1\u202f200", "250+"), ("1\u2009200", "250+"), ("1'200", "250+"), ("1’200", "250+"),
    ("30 km away, 5 staff", "10-49"),                           # "km" is no thousand
])
def test_a_head_count_in_thousands_or_with_another_separator_is_not_read_as_a_small_one(employees, band):
    assert marks.size_band(employees) == band


@pytest.mark.parametrize("written, code", [
    ("UK", "GB"), ("uk", "GB"), ("US", "US"), ("se", "SE"), ("Nordics", ""), ("nordic", ""), ("DACH", ""),
    ("Scandinavia", ""), ("Benelux", ""), ("Baltics", ""), ("EU", ""), ("Europe", ""),
])
def test_a_country_is_read_as_one_code_and_a_region_as_none(written, code):
    assert marks.facts_of({}, {"company": {"country": written}})["country"] == code


def test_a_rule_turns_away_nobody_on_a_misread_fact():
    def turned(value: dict[str, str], **facts: str) -> bool:
        company = Company(id="a", name="A", domain="a.example", website="https://a.example/", **facts)
        rule = rules.Rule(1, "disqualifier", "i", value, "active", [], "", "", {})
        return rules.Applied([rule]).check(company) is not None

    assert not turned({"reason": "too_small", "value": "1-9"}, employees="2k+")
    assert not turned({"reason": "wrong_geo", "value": "SE"}, country="Nordics")
    assert turned({"reason": "wrong_geo", "value": "GB"}, country="UK")


# ── a run that read nothing prices nothing ───────────────────────────────────


@pytest.mark.parametrize("assessed, comparable", [(0, 0), (1, 1)])
def test_only_a_run_that_assessed_a_company_prices_later_estimates(settings, store, assessed, comparable):
    preview = PlanPreview()
    preview._planned = {"seed_query": 4, "assess": 10}
    history.record_run(store, settings, "r1", plan=Plan(preview=preview), termination="diminishing_returns",
                       reviewed=False, countries=["SE"], companies=[], leads=[], fit=set(), missed=set(),
                       lines={"seed.search": CostLine(seam="seed.search", model="m", calls=2, est_eur=0.02)},
                       failed={}, assessed=assessed, fits=0, ledger=Ledger(), erased_since=history.erasure_mark(store))
    assert [r["comparable"] for r in _rows(store, "run_records")] == [comparable]


@pytest.mark.full_spine
def test_a_run_whose_search_returned_no_company_is_not_comparable(run_engine, store, monkeypatch):
    async def nothing(self, *args, **kwargs):
        return []

    monkeypatch.setattr(Discovery, "wave", nothing)
    monkeypatch.setattr(Discovery, "mine_many", nothing)
    _run, result = run_engine(n_leads=8)

    assert not result.leads and result.total_cost_eur > 0
    assert [r["comparable"] for r in _rows(store, "run_records")] == [0]


def test_a_run_that_judged_no_company_corrects_no_estimate(store):
    def finished(run_id: str, rejected: list[dict[str, str]], spent: float) -> None:
        store.create_run(run_id, "https://nordlys.example", {})
        store.update_run(run_id, status="done", plan_json={"preview": {"est_cost_eur": 2.0, "est_minutes": 5.0}},
                         result_json={"leads": [], "rejected": rejected, "elapsed_seconds": 60,
                                      "costs": [{"seam": "seed.search", "est_eur": spent}],
                                      "gap_report": {"termination": "diminishing_returns"}})

    seed = {"company_name": "A", "domain": "a.example", "stage": "seed", "reason": "x",
            "reason_code": "unresolvable_entity"}
    for i in range(3):
        finished(f"empty{i}", [], 0.03)
        finished(f"unread{i}", [seed], 0.03)
    assert store.estimate_calibration() == (1.0, 1.0)
    for i in range(3):                              # nothing delivered, but companies were read: that does say
        finished(f"read{i}", [{**seed, "stage": "criteria", "reason_code": "failed_hard_criterion"}], 1.0)
    assert store.estimate_calibration() == (0.5, 0.25)


# ── another market's history ─────────────────────────────────────────────────


def test_a_search_area_the_table_cannot_read_takes_nothing_from_a_known_market(settings, store):
    _obs(store, "de", "list_host", "verband.example", country="DE", fit=3, delivered=3,
         page="https://verband.example/mitglieder")
    _obs(store, "de", "origin", "lookalike", country="DE", miss=40)
    _obs(store, "se", "list_host", "forbundet.example", country="", fit=3, delivered=3,
         page="https://forbundet.example/medlemmar")
    _obs(store, "se", "origin", "search", country="", fit=4, delivered=4)

    unread = history.source_history(store, settings, SITE, [], multiplier=4)          # "Stockholm region"
    german = history.source_history(store, settings, SITE, ["DE"], multiplier=4)

    assert unread.list_pages == ("https://forbundet.example/medlemmar",) and set(unread.assessed) == {"search"}
    assert german.list_pages == ("https://verband.example/mitglieder",) and set(german.assessed) == {"lookalike"}


def test_a_run_whose_companies_a_rule_turned_away_is_not_reported_as_one_that_judged_none() -> None:
    from phiuto.deliver import gap_report
    from phiuto.models import GoalSpec, Rejected

    goal = GoalSpec(statement="Two leads in Sweden", brief="", n_leads=2, geographies=["Sweden"])
    rows = [Rejected(company_name="A", domain="a.example", reason_code="not_attempted", reason="asks", stage="ai_preference"),
            Rejected(company_name="B", domain="b.example", reason_code="failed_hard_criterion", reason="rule", stage="rule")]
    said = gap_report(goal, [], rows, "diminishing_returns", 2, 1).narrative
    assert "without assessing any company" not in said


@pytest.mark.parametrize("by_rule, by_criterion, advice", [
    (3, 2, "Look again at the rules you switched on, under Learned"), (2, 2, "Widen one criterion"),
    (0, 2, "Widen one criterion")])
def test_a_short_run_is_told_what_stood_in_its_way(by_rule, by_criterion, advice):
    from phiuto.deliver import gap_report
    from phiuto.models import GoalSpec, Rejected

    rows = [Rejected(company_name=f"{stage}{n}", domain=f"{stage}{n}.example", reason_code="failed_hard_criterion",
                     reason="said", stage=stage)
            for stage, count in (("rule", by_rule), ("criteria", by_criterion)) for n in range(count)]
    goal = GoalSpec(statement="Five leads in Sweden", brief="", n_leads=5, geographies=["Sweden"])
    (step,) = gap_report(goal, [], rows, "diminishing_returns", 9, 5).next_steps
    assert step.startswith(advice)
