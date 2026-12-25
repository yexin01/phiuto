"""evalkit (docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md §7, S0.7): the
arithmetic of a quality claim, what produced a result, and cost per qualified lead stated with its denominator and n.
Every page here is the synthetic fixture web."""

import json

import pytest

from phiuto.evalkit import stats
from phiuto.evalkit.__main__ import main as evalkit_main
from phiuto.evalkit.economics import DENOMINATOR, summarise
from phiuto.evalkit.versions import manifest
from phiuto.store import Store


# ── the arithmetic ───────────────────────────────────────────────────────────

def test_the_intervals_reproduce_the_published_bounds():
    lo, hi = stats.wilson(25, 25)
    assert round(lo, 3) == 0.867 and hi == 1.0               # 25 of 25 proves "above 86.7 %", no more
    assert tuple(round(x, 3) for x in stats.wilson(23, 25)) == (0.750, 0.978)
    assert round(stats.clopper_pearson(0, 100)[1], 4) == 0.0362    # zero errors in 100: at most 3.6 %
    with pytest.raises(ValueError):
        stats.wilson(3, 0)


def test_kappa_and_mcnemar_behave_at_their_edges():
    assert stats.cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    assert round(stats.cohen_kappa([1, 1, 0, 0, 1, 0], [1, 0, 0, 0, 1, 1]), 3) == 0.333
    assert stats.mcnemar_exact(5, 5) == 1.0                  # as many new errors as fixes: no evidence
    assert stats.mcnemar_exact(0, 10) < 0.01                 # ten fixes, no new errors: a real difference


# ── what produced a result, and what it cost ─────────────────────────────────

def test_the_version_manifest_names_the_formula_the_prompts_and_the_models():
    m = manifest()
    assert m["confidence_version"].startswith("confidence-")
    assert {"company.assess", "people.explore", "signal.quote_check", "approach.draft"} <= set(m["prompts"])
    assert all(len(h) == 16 for h in m["prompts"].values())
    assert m["models"]["strong"] and m["models"]["fast"]


def test_economics_states_its_denominator_and_says_when_n_is_too_small(run_engine, store, capsys, settings, monkeypatch):
    run_engine(n_leads=4)
    summary = summarise(store)
    # two qualifying leads in the golden corpus since Dalarna's given-name address stopped counting as Gunnar's (Q1 item 2)
    assert summary["runs"] == 1 and summary["qualifying"] == 2
    assert summary["denominator"] == DENOMINATOR and summary["insufficient_data"] is True
    assert summary["cost_per_qualifying_eur"] == round(summary["estimated_spend_eur"] / 2, 4)
    # the CLI prints the same, and names no company or person
    monkeypatch.setattr("phiuto.evalkit.__main__.get_settings", lambda: settings)
    assert evalkit_main(["economics"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["qualifying"] == 2
    assert "Hallsta" not in json.dumps(printed) and "Karin" not in json.dumps(printed)


def test_economics_counts_what_failed_and_cancelled_runs_spent(tmp_path):
    from phiuto.models import RunResult
    store = Store(tmp_path / "phiuto.sqlite3")
    for run_id, status, cost in (("r1", "done", 2.0), ("r2", "cancelled", 1.0), ("r3", "failed", 0.5)):
        store.create_run(run_id, "https://seller.example", {})
        store.update_run(run_id, status=status, result_json=RunResult(total_cost_eur=cost).model_dump())
    store.create_run("r4", "https://seller.example", {})       # still running: its spend is not final
    summary = summarise(store)
    assert summary["runs"] == 3 and summary["estimated_spend_eur"] == 3.5
    assert summary["runs_by_status"]["cancelled"] == {"runs": 1, "spend_eur": 1.0}
    assert summary["window"]["from"] and summary["truncated"] is False and summary["spend_is_lower_bound"]
