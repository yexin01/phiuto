"""Which criterion turns companies away, every company's verdicts side by side, and what the run did not know."""

from __future__ import annotations

from phiuto import matrix
from phiuto.deliver import gap_report, rerank_stored, scrub_rejected
from phiuto.evalkit import criteria as criteria_report
from phiuto.evalkit import scorecard
from phiuto.models import (
    Company, Criterion, CriterionResult, Evidence, GoalSpec, Lead, ModelField, ProductModel, Rejected,
    RunResult,
)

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
