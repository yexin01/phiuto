"""Every euro is attributed to the company it was spent on, and every gate refusal is counted
(docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md, S0.1).

``Lead.cost_eur`` was a meter delta taken around one company while five others were in flight, so
it charged each lead for its neighbours' calls. Cost per qualified lead — the economics north star —
cannot be computed from that. These tests pin the replacement: a context variable that each
company's own task carries."""

import asyncio

from phiuto.config import Settings
from phiuto.llm import Meter, cost_scope

KNOWN_GATES = {"people.name_title", "people.erased", "people.not_this_company", "criteria.ungrounded_verdict",
               "signals.refuted", "signals.unchecked", "approach.uncited", "search.free_cap_spent"}


def test_concurrent_companies_keep_their_own_spend_and_the_scopes_add_up_to_the_total(tmp_path):
    meter = Meter(budget_eur=10.0, settings=Settings(offline=True, data_dir=tmp_path))

    async def company(domain: str, calls: int) -> None:
        cost_scope.set(domain)                 # what assess_company does at the top of a company's task
        for _ in range(calls):
            meter.add("company.assess", "gpt-5.6-luna", 3_000, 400)
            await asyncio.sleep(0)             # interleave with the other company, as a real run does

    async def run() -> None:
        meter.add("product.model", "gpt-5.6-terra", 20_000, 2_000)        # the run's fixed cost
        await asyncio.gather(company("a.example", 3), company("b.example", 1))
        meter.add("plan.discovery", "gpt-5.6-luna", 2_000, 300)           # still fixed: the scope did not leak

    asyncio.run(run())
    a, b, fixed = meter.scope_eur("a.example"), meter.scope_eur("b.example"), meter.scope_eur("")
    assert a > 0 and abs(a - 3 * b) < 1e-4
    assert set(meter.by_scope[""]) == {"product.model", "plan.discovery"}
    assert abs(a + b + fixed - meter.total_eur) < 1e-3


def test_a_whole_run_attributes_every_lead_and_nothing_is_counted_twice(run_engine):
    run, result = run_engine(n_leads=4)
    meter = run["_llm"].meter
    for lead in result.leads:
        assert lead.company.domain in meter.by_scope, lead.company.domain
    spent = sum(sum(seams.values()) for seams in meter.by_scope.values())
    assert abs(spent - meter.total_eur) < 2e-3
    # the run's fixed costs never land on a company, and a lead's draft always does
    assert "product.model" in meter.by_scope[""]
    assert all("product.model" not in seams for scope, seams in meter.by_scope.items() if scope)
    assert "approach.draft" not in meter.by_scope[""]
    drafted = [l.company.domain for l in result.leads if l.approach]
    assert drafted and all("approach.draft" in meter.by_scope[d] for d in drafted)


def test_gate_refusals_are_counted_as_names_and_numbers_only(run_engine):
    run, _result = run_engine(n_leads=4)
    refusals = run["_llm"].meter.refusals
    assert refusals, "the golden corpus plants fabrications; the gates must have refused some"
    assert set(refusals) <= KNOWN_GATES
    assert all(isinstance(n, int) and n > 0 for n in refusals.values())
    # the golden corpus plants people no page names with that title (Mallory, Spöke…): the name-and-
    # title gate must have refused them, and the count says so without saying who they were
    assert refusals.get("people.name_title", 0) >= 1
    assert refusals.get("criteria.ungrounded_verdict", 0) >= 1      # a verdict with no quote on the site
