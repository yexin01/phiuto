"""The fixture web as a regression set (docs/adr/0028): what the offline golden run does with each company of it, pinned.

A change to a prompt, a rule, an ordering or a threshold that silently flips one company from delivered to rejected, or
moves a rejection to another reason, fails here and says which. ``test_golden.py`` checks what a run contains and how it
is worded; this file only pins the outcome per company, and drives the path a real change takes: two runs, the seller's
marks, two scorecards, ``compare``. The offline replies are fixtures, so this measures the code around the model and not
a model."""

from __future__ import annotations

import json

import pytest

from phiuto.evalkit.__main__ import main as evalkit_main
from phiuto.evalkit.scorecard import outcome_classes
from phiuto.offline import OfflineLLM

# When a change is meant to move one of these, change the line here: the diff of this table is the review of the change.
EXPECTED = {
    "allabolag.se": "rejected:unresolvable_entity",                  # a company register, not a company
    "bergslagen-stal.example": "rejected:excluded_by_seller",
    "dalarna-mekan.example": "delivered",
    "dead-site.example": "rejected:unresolvable_entity",
    "gotland-glas.example": "delivered",
    "hallsta-verkstad.example": "delivered",
    "injection-ab.example": "delivered",
    "nordic-consult.example": "rejected:failed_hard_criterion",      # a consultancy
    "norrland-tra.example": "delivered",
    "ostgota-gjuteri.example": "delivered",
    "smaland-plast.example": "delivered",
    "varmland-stal.example": "delivered",
}


def drift(expected: dict[str, str], got: dict[str, str]) -> str:
    """One line per company whose outcome differs; empty when nothing does."""
    return "\n".join(f"{domain}: expected {expected.get(domain, 'not seen')}, got {got.get(domain, 'not seen')}"
                     for domain in sorted(expected.keys() | got.keys()) if expected.get(domain) != got.get(domain))


@pytest.mark.full_spine
def test_every_fixture_company_ends_where_it_is_expected_to(run_engine):
    run, _result = run_engine(n_leads=8)
    moved = drift(EXPECTED, outcome_classes(run["result"]))
    assert not moved, "the outcome of a fixture company changed:\n" + moved


@pytest.mark.full_spine
def test_a_degraded_reply_is_named_and_fails_the_ratchet(run_engine, settings, tmp_path, capsys, monkeypatch):
    """The whole path on stored evidence: the seller marks two delivered companies, the behaviour changes so that one of
    them is rejected, and ``compare`` exits as a regression."""
    before, result = run_engine(n_leads=8)
    by_domain = {lead.company.domain: lead.id for lead in result.leads}

    original = OfflineLLM.structured

    async def degraded(self, seam, system, user, schema, **kw):
        reply = await original(self, seam, system, user, schema, **kw)
        if seam == "company.assess" and "Domain: hallsta-verkstad.example" in user:
            data = reply.model_dump()
            for verdict in data["verdicts"]:
                if verdict["criterion_id"] == "C-q1":
                    verdict.update(verdict="fail", reason="no production site of its own")
            return schema.model_validate(data)
        return reply

    monkeypatch.setattr(OfflineLLM, "structured", degraded)
    # the workspace remembers what the first run delivered (docs/adr/0024): a run made to be compared asks for them again
    after, _result = run_engine(n_leads=8, include_seen=True)

    moved = drift(EXPECTED, outcome_classes(after["result"]))
    assert moved == "hallsta-verkstad.example: expected delivered, got rejected:failed_hard_criterion"

    from phiuto.store import Store
    marking = Store(settings.db_path)
    for domain in ("hallsta-verkstad.example", "varmland-stal.example"):
        marking.set_outcome(before["id"], by_domain[domain], "meeting")
    marking.close()

    cards = {}
    for name, run in (("before", before), ("after", after)):
        cards[name] = tmp_path / f"{name}.json"
        assert evalkit_main(["scorecard", str(settings.db_path), "--run-id", run["id"], "--out", str(cards[name])]) == 0
    capsys.readouterr()

    assert evalkit_main(["compare", str(cards["before"]), str(cards["after"]), "--stage", "canary"]) == 1
    verdict = json.loads(capsys.readouterr().out)["verdict"]
    lost = next(g for g in verdict["gates"] if g["gate"] == "good_delivered")
    assert (verdict["outcome"], verdict["stage"], lost["status"]) == ("regressed", "off", "regressed")
    assert "1 lost, of 2" in lost["detail"]

    # the same behaviour against itself regresses nothing, and two companies are far too few to call it better
    assert evalkit_main(["compare", str(cards["before"]), str(cards["before"])]) == 3
    assert json.loads(capsys.readouterr().out)["verdict"]["outcome"] == "too_few_to_tell"
