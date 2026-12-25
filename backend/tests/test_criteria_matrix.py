"""Which criterion turns companies away, every company's verdicts side by side, and what the run did not know."""

from __future__ import annotations

import asyncio
import json

import pytest

from phiuto import config, matrix, qualify
from phiuto.context import site_map
from phiuto.deliver import gap_report, rerank_stored, scrub_rejected
from phiuto.evalkit import criteria as criteria_report
from phiuto.evalkit import scorecard
from phiuto.models import (
    Company, Criterion, CriterionResult, Evidence, GoalSpec, Lead, ModelField, ProductModel, Rejected,
    RunResult,
)
from phiuto.publicview import public_view
from phiuto.qualify import _second_look, looked_again, page_shares
from phiuto.schemas import CriterionVerdictOut
from tests.conftest import CSRF, SITE, await_status
from tests.test_second_look import LLM, Gateway, _ctx as looks_ctx, _page as page

SECTOR, OWN, NOT_FOR = ("Operates in one of these sectors: Manufacturing", "Runs its own production sites",
                        "Is NOT this kind of company: consultancies")
CRITERIA = [Criterion(id="C-sector", kind="hard", text=SECTOR), Criterion(id="C-q1", kind="hard", text=OWN),
            Criterion(id="C-d1", kind="hard", text=NOT_FOR), Criterion(id="C-size", kind="soft", text="Has 10–50 staff")]


def goal(criteria: list[Criterion] = CRITERIA) -> GoalSpec:
    return GoalSpec(statement="find", n_leads=5, criteria=criteria)


def verdicts(**by_id: str) -> list[CriterionResult]:
    """``verdicts(sector="pass", q1="fail")`` as the assessment stores them."""
    texts = {c.id: c for c in CRITERIA}
    out = []
    for short, verdict in by_id.items():
        criterion = texts[f"C-{short}"]
        out.append(CriterionResult(criterion_id=criterion.id, text=criterion.text, kind=criterion.kind, verdict=verdict,
                                   reason="because", evidence=[Evidence(url="https://a.example/", quote="we make things")]))
    return out


def lead(name: str, status: str = "company_only", **by_id: str) -> Lead:
    return Lead(id=name, status=status, criteria=verdicts(**by_id),
                company=Company(id=name, name=name, domain=f"{name}.example", website=f"https://{name}.example/"))


def turned_away(name: str, criterion: str, **by_id: str) -> Rejected:
    return Rejected(company_name=name, domain=f"{name}.example", reason_code="failed_hard_criterion", stage="criteria",
                    reason="no", criterion_id=f"C-{criterion}", criteria=verdicts(**by_id))


def a_run() -> tuple[list[Lead], list[Rejected]]:
    leads = [lead("a", sector="pass", q1="pass", d1="pass", size="undecidable"),
             lead("b", sector="pass", q1="undecidable", d1="pass", size="pass")]
    rejected = [turned_away("c", "q1", sector="pass", q1="fail", d1="pass", size="pass"),
                turned_away("d", "q1", sector="undecidable", q1="fail", d1="fail", size="fail"),
                turned_away("e", "sector", sector="fail", q1="fail", d1="pass", size="undecidable"),
                # never judged: already known, and a site that could not be read
                Rejected(company_name="f", domain="f.example", reason_code="already_known", stage="memory", reason="known"),
                Rejected(company_name="g", domain="g.example", reason_code="unresolvable_entity", reason="unread")]
    return leads, rejected


def counts(funnel) -> dict[str, tuple[int, int, int]]:
    return {step.criterion_id: (step.passed, step.failed, step.untestable) for step in funnel}


# ── which criterion turned them away ─────────────────────────────────────────


def test_every_criterion_is_counted_over_the_companies_that_were_judged():
    leads, rejected = a_run()
    funnel = matrix.criteria_funnel(CRITERIA, leads, rejected)
    assert counts(funnel) == {"C-sector": (3, 1, 1), "C-q1": (1, 3, 1), "C-d1": (4, 1, 0), "C-size": (2, 1, 2)}
    assert [step.label for step in funnel] == [c.text for c in CRITERIA]       # the goal's order and its own words
    assert funnel[1].count == 3 and funnel[1].note == "1 passed, 3 failed, 1 could not be tested"


def test_a_run_that_judged_nobody_has_no_funnel():
    assert matrix.criteria_funnel(CRITERIA, [], [Rejected(company_name="x", reason_code="duplicate", reason="")]) == []


def test_the_report_names_the_criterion_that_turned_away_more_than_half():
    leads, rejected = a_run()
    funnel = matrix.criteria_funnel(CRITERIA, leads, rejected)
    report = gap_report(goal(), leads, rejected, "goal_satisfied", 7, 6, criteria_funnel=funnel)
    assert f"The criterion that turned away the most: “{OWN}” — 3 of the 5 companies assessed failed it." \
        in report.narrative
    assert report.criteria_funnel == funnel


def test_exactly_half_or_a_soft_criterion_is_not_named():
    half = [turned_away("a", "q1", q1="fail", size="fail"), turned_away("b", "q1", q1="fail", size="fail")]
    leads = [lead("c", q1="pass", size="fail"), lead("d", q1="pass", size="fail")]
    funnel = matrix.criteria_funnel(CRITERIA, leads, half)
    assert counts(funnel)["C-size"] == (0, 4, 0)                            # every company failed the soft one
    assert matrix.most_rejecting(funnel) == ""


def test_a_report_without_a_funnel_reads_as_it_did():
    plain = gap_report(goal(), [], [], "goal_satisfied", 0, 0)
    assert "turned away" not in plain.narrative
    assert not {"criteria_funnel", "market_estimate", "looked_again", "criteria_settled"} & set(plain.model_dump())


def test_an_erasure_recount_keeps_the_funnel():
    leads, rejected = a_run()
    funnel = matrix.criteria_funnel(CRITERIA, leads, rejected)
    stored = RunResult(leads=leads, rejected=rejected,
                       gap_report=gap_report(goal(), leads, rejected, "goal_satisfied", 7, 6, criteria_funnel=funnel))
    again = rerank_stored(stored.model_dump())["gap_report"]
    assert again["criteria_funnel"] == stored.model_dump()["gap_report"]["criteria_funnel"]
    assert "turned away the most" in again["narrative"]


def test_a_visitor_keeps_no_verdicts_of_a_company_left_out():
    _leads, rejected = a_run()
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="x"),
                         category=ModelField(value="y"))
    kept = scrub_rejected(rejected, model, goal(), set())
    assert all(not r.criteria and "criteria" not in r.model_dump() for r in kept)


def test_a_rejection_that_judged_nothing_is_stored_as_it_always_was():
    plain = Rejected(company_name="x", reason_code="unresolvable_entity", reason="unread")
    assert set(plain.model_dump()) == {"company_name", "domain", "reason_code", "reason", "stage", "evidence"}


def test_a_run_records_which_criterion_rejected_and_counts_it(run_engine):
    run, result = run_engine(n_leads=4)
    consult = next(r for r in result.rejected if r.company_name == "Nordic Consult AB")
    failed = [c for c in consult.criteria if c.kind == "hard" and c.verdict == "fail"]
    assert consult.criterion_id == failed[0].criterion_id and consult.reason.startswith(failed[0].text + " — ")
    for r in result.rejected:
        assert bool(r.criterion_id) == (r.reason_code == "failed_hard_criterion"), r.company_name

    judged = [x.criteria for x in result.leads] + [r.criteria for r in result.rejected if r.criteria]
    funnel = result.gap_report.criteria_funnel
    assert [step.criterion_id for step in funnel] == [c["id"] for c in run["goal"]["criteria"]]
    for step in funnel:
        seen = [c.verdict for company in judged for c in company if c.criterion_id == step.criterion_id]
        assert (step.passed, step.failed, step.untestable) == (
            seen.count("pass"), seen.count("fail"), seen.count("undecidable")), step.label
        assert len(seen) == len(judged)


def test_the_criteria_report_reads_the_rejecting_criterion_off_its_id():
    stored = {"criteria": [c.model_dump() for c in CRITERIA]}
    gone = [{"reason_code": "failed_hard_criterion", "reason": "reworded since", "criterion_id": "C-q1"},
            {"reason_code": "failed_hard_criterion", "reason": f"{SECTOR} — stored before rejections carried an id"},
            {"reason_code": "failed_hard_criterion", "reason": "nothing to go by", "criterion_id": "C-gone"}]
    report = criteria_report.report([{"id": "r", "goal": stored, "result": {"rejected": gone, "leads": []}}],
                                    scorecard.Labels())
    assert {row["criterion"]: row["decided_rejections"] for row in report["criteria"]} == {"C-q1": 1, "C-sector": 1}
    assert report["rejections_not_attributed"] == 1


# ── company by criterion ─────────────────────────────────────────────────────


def test_the_grid_lays_out_the_stored_verdicts_of_every_judged_company():
    leads, rejected = a_run()
    stored = RunResult(leads=leads, rejected=rejected).model_dump()
    table = matrix.grid(stored, goal().model_dump())
    assert [c["id"] for c in table["criteria"]] == ["C-sector", "C-q1", "C-d1", "C-size"]
    assert [(row["company"], row["rejected"]) for row in table["rows"]] == [
        ("a", False), ("b", False), ("c", True), ("d", True), ("e", True)]     # f and g were never judged
    d = table["rows"][3]
    assert d["reason_code"] == "failed_hard_criterion" and d["domain"] == "d.example"
    assert [cell["verdict"] for cell in d["cells"]] == ["undecidable", "fail", "fail", "fail"]
    assert d["cells"][1]["evidence"][0]["quote"] == "we make things" and d["cells"][1]["reason"] == "because"


def test_a_company_with_no_verdict_for_a_criterion_has_an_empty_cell():
    stored = RunResult(leads=[lead("a", sector="pass")]).model_dump()
    assert matrix.grid(stored, goal().model_dump())["rows"][0]["cells"][1] is None


def test_there_is_no_grid_before_anything_was_judged():
    assert matrix.grid(None, goal().model_dump()) is None
    assert matrix.grid(RunResult().model_dump(), goal().model_dump()) is None
    assert matrix.grid(RunResult(leads=[lead("a", sector="pass")]).model_dump(), None) is None


def test_the_sellers_run_view_carries_the_grid_and_the_public_view_none_of_the_new_fields(serve):
    client = serve()
    run_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 3}}, headers=CSRF).json()["run_id"]
    await_status(client, run_id, "done")
    shown = client.get(f"/api/runs/{run_id}").json()
    result = shown["result"]
    assert [c["id"] for c in shown["grid"]["criteria"]] == [c["id"] for c in shown["goal"]["criteria"]]
    judged = [x for x in result["leads"] if x["criteria"]] + [r for r in result["rejected"] if r.get("criteria")]
    assert len(shown["grid"]["rows"]) == len(judged) > len(result["leads"])
    assert result["gap_report"]["criteria_funnel"]

    public = public_view(shown, token="t")
    assert public["result"]["rejected"] and public["result"]["gap_report"]
    for gone in public["result"]["rejected"]:
        assert not {"criteria", "criterion_id"} & set(gone)
    for new in ("criteria_funnel", "market_estimate", "looked_again", '"grid"', '"questions"'):
        assert new not in json.dumps(public), new


# ── a second look, by the criterion's own words ──────────────────────────────

LINKS = ('<html><body><h1>Acme Verkstad</h1><p>' + "Vi tillverkar delar åt industrin sedan 1950. " * 6 +
         '</p><a href="/products">Produkter</a><a href="/vart-lager">Vårt lager</a><a href="/kvalitet">Kvalitet</a>'
         '<a href="/team/lager">Vårt lagerteam</a><a href="https://elsewhere.example/lager">Partnerlager</a></body></html>')
STOCK = "<html><body><p>We run our own warehouse in Borås with twelve loading bays. " + "Pallar. " * 40 + "</p></body></html>"
QUALITY = "<html><body><p>Our quality system is certified to ISO 9001 since 2012. " + "Rutiner. " * 40 + "</p></body></html>"
WAREHOUSE = Criterion(id="C-q1", kind="hard", text="Runs its own warehouse")
CERTIFIED = Criterion(id="C-q2", kind="hard", text="Holds an ISO 9001 certificate")


def second_look(tmp_path, criteria, verdicts, **kwargs):
    """One assessment's second look over a home page that links to several unread pages."""
    home = page("https://acme.se/", LINKS)
    gateway = Gateway({"https://acme.se/vart-lager": page("https://acme.se/vart-lager", STOCK),
                       "https://acme.se/kvalitet": page("https://acme.se/kvalitet", QUALITY)})
    llm = LLM(verdicts)
    ctx = looks_ctx(tmp_path, llm, gateway)
    results = [CriterionResult(criterion_id=c.id, text=c.text, kind=c.kind, verdict="undecidable") for c in criteria]
    out = asyncio.run(_second_look(ctx, goal(criteria), results, [home], site_map(home.page), "hints", {}, None, **kwargs))
    return ctx, gateway, llm, {r.criterion_id: r for r in out}


def test_the_page_is_chosen_by_the_criterions_words_and_settles_it(tmp_path):
    found = CriterionVerdictOut(criterion_id="C-q1", verdict="pass", quote="We run our own warehouse in Borås",
                                source_url="https://acme.se/vart-lager", reason="stated")
    ctx, gateway, llm, out = second_look(tmp_path, [WAREHOUSE], [found])
    assert gateway.fetched == ["https://acme.se/vart-lager"]        # not the products page, not the team's, not elsewhere
    assert out["C-q1"].verdict == "pass" and out["C-q1"].evidence[0].url == "https://acme.se/vart-lager"
    assert [seam for seam, _user in llm.calls] == ["company.assess"]        # one further call, for this criterion alone
    tally = looked_again(ctx)
    assert (tally.pages, tally.companies, tally.settled) == (1, 1, 1)


def test_two_criteria_on_two_pages_cost_two_pages_and_one_call(tmp_path):
    ctx, gateway, llm, _out = second_look(tmp_path, [WAREHOUSE, CERTIFIED], [])
    assert gateway.fetched == ["https://acme.se/vart-lager", "https://acme.se/kvalitet"]
    assert len(llm.calls) == 1 and "loading bays" in llm.calls[0][1] and "ISO 9001 since 2012" in llm.calls[0][1]
    assert (looked_again(ctx).pages, looked_again(ctx).companies, looked_again(ctx).settled) == (2, 1, 0)


@pytest.mark.parametrize("allowed, fetched", [(0, 0), (1, 1), (2, 2), (7, 2)])
def test_a_company_is_read_for_no_more_pages_than_it_is_allowed(tmp_path, allowed, fetched):
    ctx, gateway, llm, _out = second_look(tmp_path, [WAREHOUSE, CERTIFIED], [], allowed=allowed)
    assert len(gateway.fetched) == fetched == looked_again(ctx).pages and len(llm.calls) == bool(fetched)


@pytest.mark.parametrize("left, companies, shares", [
    (20, 3, [2, 2, 2]), (5, 3, [2, 2, 1]), (3, 3, [1, 1, 1]), (2, 4, [1, 1, 0, 0]), (0, 2, [0, 0]), (-1, 2, [0, 0]),
    (20, 0, []),
])
def test_a_runs_pages_are_shared_out_by_rank_and_never_exceeded(left, companies, shares):
    assert page_shares(left, companies) == shares


@pytest.mark.parametrize("word, cap", [("", 20), ("0", 0), ("500", 100), ("-3", 0)])
def test_the_runs_page_cap_is_a_bounded_setting(monkeypatch, tmp_path, word, cap):
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_SECOND_LOOK_MAX": word, "PHIUTO_DATA_DIR": str(tmp_path)})
    assert config.get_settings().second_look_max == cap


def test_the_engine_shares_the_cap_out_by_rank_and_reports_what_was_looked_at_again(run_engine, settings,
                                                                                   monkeypatch):
    given: list[int] = []

    async def counted(ctx, goal_, results, pages, smap, hints, on_file, geo, domain, allowed):
        given.append(allowed)
        if allowed:                                                     # stands in for a look that settled two
            tally = looked_again(ctx)
            tally.pages, tally.companies, tally.settled = tally.pages + 1, tally.companies + 1, tally.settled + 2
        return results

    monkeypatch.setattr(qualify, "_second_look", counted)
    settings.second_look_max = 3
    _run, result = run_engine(n_leads=4)
    assert sum(given) == 3 and set(given) == {0, 1}                     # one page each to the three ranked first
    assert (result.gap_report.looked_again, result.gap_report.criteria_settled) == (3, 6)

    settings.second_look_max = 0
    given.clear()
    _run, off = run_engine(n_leads=4, include_seen=True)
    assert set(given) == {0} and not {"looked_again", "criteria_settled"} & set(off.gap_report.model_dump())


def test_an_unread_people_page_is_never_the_second_look(tmp_path):
    team_only = ('<html><body><h1>Acme</h1><p>' + "Vi tillverkar delar. " * 12 +
                 '</p><a href="/team">Our warehouse team</a><a href="/about">About</a></body></html>')
    home, about = page("https://acme.se/", team_only), page(
        "https://acme.se/about", '<html><body><p>' + "Om oss. " * 40 + '</p><a href="/who">Meet the team</a></body></html>')
    gateway, llm = Gateway({}), LLM([])
    results = [CriterionResult(criterion_id="C-q1", text=WAREHOUSE.text, kind="hard", verdict="undecidable")]
    asyncio.run(_second_look(looks_ctx(tmp_path, llm, gateway), goal([WAREHOUSE]), results, [home, about],
                             site_map(home.page), "hints", {}, None))
    assert gateway.fetched == [] and llm.calls == []
