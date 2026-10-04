"""evalkit (docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md §7, S0.7): the
arithmetic of a quality claim, a frozen web that replays with no network, and cost per qualified
lead stated with its denominator and n. Every page here is the synthetic fixture web."""

import asyncio
import json

import httpx
import pytest

from phiuto.config import Settings
from phiuto.engine import FIXTURE_WEB, Engine
from phiuto.evalkit import stats
from phiuto.evalkit.__main__ import main as evalkit_main
from phiuto.evalkit.economics import DENOMINATOR, summarise
from phiuto.evalkit.snapshot import RecordingTransport, Snapshot
from phiuto.evalkit.versions import manifest
from phiuto.gateway import Gateway, fixture_transport
from phiuto.models import RunOptions
from phiuto.store import Store


# ── the arithmetic ───────────────────────────────────────────────────────────

def test_the_intervals_reproduce_the_published_bounds():
    lo, hi = stats.wilson(25, 25)
    assert round(lo, 3) == 0.867 and hi == 1.0               # 25 of 25 proves "above 86.7 %", no more
    assert tuple(round(x, 3) for x in stats.wilson(23, 25)) == (0.750, 0.978)
    assert round(stats.clopper_pearson(0, 100)[1], 4) == 0.0362    # zero errors in 100: at most 3.6 %
    assert stats.n_required(0.9, 0.05) == 139 and stats.n_required(0.5, 0.05) == 385
    with pytest.raises(ValueError):
        stats.wilson(3, 0)


def test_kappa_and_mcnemar_behave_at_their_edges():
    assert stats.cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    assert round(stats.cohen_kappa([1, 1, 0, 0, 1, 0], [1, 0, 0, 0, 1, 1]), 3) == 0.333
    assert stats.mcnemar_exact(5, 5) == 1.0                  # as many new errors as fixes: no evidence
    assert stats.mcnemar_exact(0, 10) < 0.01                 # ten fixes, no new errors: a real difference


def test_prediction_powered_inference_corrects_a_judge_that_is_too_generous():
    # the truth: 90 % correct. The judge says "correct" for everything.
    human = [1.0] * 45 + [0.0] * 5
    judge_on_human = [1.0] * 50
    judge_on_rest = [1.0] * 1000
    est, lo, hi = stats.ppi_mean(human, judge_on_human, judge_on_rest)
    assert round(est, 3) == 0.9 and lo < 0.9 < hi and hi < 1.0     # the judge alone would have said 100 %


# ── a frozen web ─────────────────────────────────────────────────────────────

def _run_with_gateway(tmp_path, gateway_for, monkeypatch) -> dict:
    import phiuto.engine as engine_module
    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0)
    store = Store(settings.db_path)
    monkeypatch.setattr(engine_module, "make_gateway", lambda s, st: gateway_for(s, st))

    async def go():
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        return store.get_run(run_id)
    run = asyncio.run(go())
    assert run["status"] == "done", run.get("error")
    return run


def _statuses(run: dict) -> dict[str, str]:
    return {lead["company"]["name"]: lead["status"] for lead in run["result"]["leads"]}


def test_a_captured_run_replays_to_the_same_leads_with_no_network(tmp_path, monkeypatch):
    snap = tmp_path / "snap"
    recorded = _run_with_gateway(tmp_path / "a", lambda s, st: Gateway(
        s, st, transport=RecordingTransport(fixture_transport(FIXTURE_WEB), snap), trust_transport=True), monkeypatch)
    frozen = Snapshot(snap)
    assert frozen.index, "the capture recorded nothing"
    replayed = _run_with_gateway(tmp_path / "b", lambda s, st: Gateway(
        s, st, transport=frozen.transport, trust_transport=True), monkeypatch)
    assert _statuses(replayed) == _statuses(recorded)
    assert frozen.misses == []


def test_a_url_the_snapshot_never_saw_is_a_miss_not_a_network_call(tmp_path):
    frozen = Snapshot(tmp_path)                              # empty

    async def ask():
        async with httpx.AsyncClient(transport=frozen.transport) as client:
            return await client.get("https://fiktivia.example/om?lang=sv")
    assert asyncio.run(ask()).status_code == 599
    assert frozen.misses == ["https://fiktivia.example/om?lang=sv"]


def test_recording_real_pages_is_refused_until_the_assessment_covers_it(tmp_path):
    with pytest.raises(TypeError, match="E6"):
        RecordingTransport(httpx.AsyncHTTPTransport(), tmp_path)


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


def _snapshot_of(tmp_path, url: str, body: bytes):
    import hashlib
    (tmp_path / "blobs").mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(body).hexdigest()
    (tmp_path / "blobs" / digest).write_bytes(body)
    (tmp_path / "manifest.jsonl").write_text(json.dumps({"url": url, "status": 200, "sha256": digest,
                                                         "content_type": "text/html", "location": ""}) + "\n")
    return digest


def _get(frozen: Snapshot, url: str) -> httpx.Response:
    async def ask():
        async with httpx.AsyncClient(transport=frozen.transport) as client:
            return await client.get(url)
    return asyncio.run(ask())


def test_replay_is_keyed_by_the_full_url_query_string_included(tmp_path):
    _snapshot_of(tmp_path, "https://fiktivia.example/om?lang=sv", b"<html>sv</html>")
    frozen = Snapshot(tmp_path)
    assert _get(frozen, "https://fiktivia.example/om?lang=sv").content == b"<html>sv</html>"
    assert _get(frozen, "https://fiktivia.example/om?lang=en").status_code == 599
    assert frozen.misses == ["https://fiktivia.example/om?lang=en"]


def test_a_changed_blob_or_a_manifest_path_is_never_served_as_the_graded_page(tmp_path):
    digest = _snapshot_of(tmp_path, "https://fiktivia.example/", b"<html>graded</html>")
    (tmp_path / "blobs" / digest).write_bytes(b"<html>edited later</html>")
    assert _get(Snapshot(tmp_path), "https://fiktivia.example/").status_code == 599
    (tmp_path / "manifest.jsonl").write_text(json.dumps({"url": "https://x.example/", "status": 200,
                                                         "sha256": "../../../../etc/hosts"}) + "\n")
    assert Snapshot(tmp_path).index == {}                      # a blob name is a digest, never a path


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
