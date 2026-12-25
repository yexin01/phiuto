"""Scorecards, the reports over a workspace and the commands that read them (docs/adr/0028). Hand-built runs with
invented companies; no network, no key, no model."""

from __future__ import annotations

import ast
import hashlib
import importlib
import json
import os
import sqlite3
import stat
from pathlib import Path

import pytest

import phiuto
from phiuto.evalkit import criteria, dbread, jevreport, liverun, scorecard, versions
from phiuto.evalkit.__main__ import main as evalkit_main
from phiuto.evalkit.ratchet import ratchet
from phiuto.store import Store
from tests.test_offline_seams import _seams

PACKAGE = Path(phiuto.__file__).resolve().parent


def proof(grounded: bool = True) -> list[dict]:
    return [{"url": "https://a.example/om", "quote": "we make pumps", "grounded": grounded}]


def criterion(ident: str, verdict: str, text: str = "Runs its own production sites", kind: str = "hard",
              evidence: list | None = None) -> dict:
    return {"criterion_id": ident, "text": text, "kind": kind, "verdict": verdict,
            "evidence": proof() if evidence is None else evidence}


def lead(ident: str, domain: str, rank: int = 1, status: str = "qualifying", fit: float = 0.9, person: float | None = None,
         criteria_: list | None = None, signals: list | None = None) -> dict:
    return {"id": ident, "rank": rank, "status": status, "company": {"name": f"Verkstad {ident} AB", "domain": domain},
            "person": None if person is None else {"name": "Anna Exempel", "title": "VD"},
            "confidence": {"company_fit": fit, "person_identification": person or 0.0},
            "criteria": criteria_ or [], "signals": signals or []}


def gone(domain: str, code: str, reason: str = "no", stage: str = "criteria") -> dict:
    return {"company_name": f"Borta {domain}", "domain": domain, "reason_code": code, "reason": reason, "stage": stage}


def result(leads: list, rejected: list | None = None, cost: float = 1.0, seconds: float = 60.0) -> dict:
    return {"leads": leads, "rejected": rejected or [], "total_cost_eur": cost, "elapsed_seconds": seconds,
            "costs": [{"seam": "company.assess", "model": "model-a", "est_eur": cost}]}


RUN_1 = {"id": "r1", "status": "done", "result": result(
    [lead("L1", "a.example", 1, fit=0.9, person=0.8, criteria_=[criterion("C-q1", "pass"), criterion("C-d1", "undecidable", evidence=[])],
          signals=[{"verified": True, "date": "2026-12-01"}]),
     lead("L2", "www.B.example", 2, "unreachable", fit=0.7, person=0.5, criteria_=[criterion("C-q1", "pass", evidence=[])],
          signals=[{"verified": False, "date": "2026-12-01"}]),
     lead("L3", "c.example", 3, "company_only", fit=0.6, criteria_=[criterion("C-size", "fail", "Has 50 people", "soft")])],
    [gone("d.example", "failed_hard_criterion"), gone("e.example", "not_attempted"), gone("f.example", "excluded_by_seller")],
    cost=2.0, seconds=120.0)}
RUN_2 = {"id": "r2", "status": "failed", "result": result(
    [lead("L4", "a.example", 1, fit=0.9)], [gone("b.example", "failed_hard_criterion")])}
RUN_3 = {"id": "r3", "status": "done", "result": None}              # ended before its first snapshot
MARKS = [("r1", "L1", "meeting"), ("r1", "L2", "wrong_person"), ("r1", "L2", "bad_fit")]


def case(domain: str, seller: str = "") -> str:
    return hashlib.sha256(f"{seller} {domain}".encode()).hexdigest()[:16]


# ── the label reader ─────────────────────────────────────────────────────────

def test_the_label_reader_keeps_what_a_later_mark_says_nothing_about():
    marks = scorecard.lead_marks([("r", "a", "meeting"), ("r", "a", "lost"), ("r", "b", "replied"), ("r", "b", "bad_fit"),
                                  ("r", "c", "contact"), ("r", "d", "meeting"), ("r", "d", "")])
    assert (marks[("r", "a")].company_fit, marks[("r", "a")].person) == (True, True)    # a lost deal un-says nothing
    assert (marks[("r", "b")].company_fit, marks[("r", "b")].person) == (False, True)
    assert (marks[("r", "c")].company_fit, marks[("r", "c")].person) == (None, None)    # marked, and no label
    assert ("r", "d") not in marks                                                       # an empty mark takes them back


def test_a_company_takes_the_latest_word_said_about_it_in_any_run():
    runs = [{"id": "old", "result": result([lead("x", "a.example")])}, {"id": "new", "result": result([lead("y", "A.example")])}]
    said = scorecard.labels_of([("old", "x", "meeting"), ("new", "y", "bad_fit"), ("swept", "z", "won")], runs)
    assert said.companies == {("", "a.example"): False} and said.unplaced == 1
    assert scorecard.labels_of([("new", "y", "bad_fit"), ("old", "x", "meeting")], runs).companies \
        == {("", "a.example"): True}


def test_what_one_seller_said_about_a_company_does_not_label_it_for_another():
    mine = {"id": "m", "status": "done", "seller": "pumps.example", "result": result([lead("x", "a.example")])}
    theirs = {"id": "t", "status": "done", "seller": "paint.example", "result": result([lead("y", "a.example")])}
    said = scorecard.labels_of([("m", "x", "bad_fit")], [mine])
    card = scorecard.build([theirs], said)
    assert card["metrics"]["bad_fit_share"]["value"] is None and card["cases"] == {scorecard.GOOD: {}, scorecard.BAD: {}}
    again = scorecard.build([{**mine, "id": "m2", "result": result([], [gone("a.example", "failed_hard_criterion")])}], said)
    assert again["cases"][scorecard.BAD] == {case("a.example", "pumps.example"): True}


# ── the numbers ──────────────────────────────────────────────────────────────

def built(k: int = 10) -> dict:
    return scorecard.build([RUN_1, RUN_2, RUN_3], scorecard.labels_of(MARKS, [RUN_1, RUN_2]), k=k)


def test_every_metric_of_a_scorecard_by_hand():
    card = built()
    m = card["metrics"]
    value = {name: (entry["value"], entry.get("k"), entry["n"]) for name, entry in m.items()}
    # labelled leads: L1 fitted, L2 did not, L4 fitted (the same company as L1, so the label follows it)
    assert value["precision_at_10"] == (round(2 / 3, 6), 2, 3)
    assert value["bad_fit_share"] == (0.25, 1, 4) and m["bad_fit_share"]["support"] == 3
    assert value["wrong_person_share"] == (0.5, 1, 2) and m["wrong_person_share"]["support"] == 2
    # claims: L1 stated, unknown, stated (signal); L2 inferred, inferred (unverified signal); L3 stated
    assert value["stated_claim_share"] == (0.5, 3, 6)
    assert value["inferred_claim_share"][1:] == (2, 6) and value["unknown_claim_share"][1:] == (1, 6)
    assert value["verified_dated_signal_share"] == (0.25, 1, 4)
    assert value["leads_per_run"] == (2.0, None, 2) and m["leads_per_run"]["sd"] == pytest.approx(2 ** 0.5, abs=1e-5)
    assert value["qualifying_per_run"][0] == 1.0 and value["cost_per_run_eur"][0] == 1.5
    assert value["minutes_per_run"][0] == 1.5 and value["median_cost_per_run_eur"][0] == 1.5
    assert value["cost_per_qualifying_eur"] == (1.5, None, 2)                           # 3 EUR over 2 qualifying
    # calibration of company_fit over (0.9, yes), (0.7, no), (0.9, yes): bins .7 off by .7 once, .9 off by .1 twice
    assert m["ece_company_fit"]["value"] == pytest.approx(0.3) and m["brier_company_fit"]["value"] == pytest.approx(0.17)
    assert m["ece_person_identification"]["n"] == 2                                     # the leads marked themselves
    assert m["precision_at_10"]["interval"][0] < 2 / 3 < m["precision_at_10"]["interval"][1]
    assert card["source"] == {"from": "runs", "runs": 3, "by_status": {"done": 2, "failed": 1}, "runs_without_result": 1,
                              "leads": 4, "marked_leads": 2, "k": 10,
                              "labelled_companies": {"fitted": 1, "did_not_fit": 1},
                              "marked_leads_without_a_stored_result": 0}
    assert card["models_billed"] == {"company.assess": ["model-a"]} and card["manifest"] is None


def test_precision_at_one_reads_the_top_of_each_run():
    entry = built(k=1)["metrics"]["precision_at_1"]
    assert (entry["k"], entry["n"]) == (2, 2)
    with pytest.raises(ValueError):
        built(k=0)


def test_nobody_marked_anything_reads_as_unknown_not_as_no_bad_leads():
    m = scorecard.build([RUN_1])["metrics"]
    for name in ("precision_at_10", "bad_fit_share", "wrong_person_share", "ece_company_fit"):
        assert m[name]["value"] is None, name
    assert m["leads_per_run"]["value"] == 3.0 and m["leads_per_run"]["sd"] is None
    assert scorecard.build([])["metrics"]["stated_claim_share"]["value"] is None


def test_the_cases_credit_only_what_the_behaviour_itself_did():
    cards = built()["cases"]
    assert cards[scorecard.GOOD] == {case("a.example"): True}
    assert cards[scorecard.BAD] == {case("b.example"): False}                  # delivered once: not right every time

    def judged(rejected: list, wanted: str) -> dict:
        marked = [{"id": "m", "result": result([lead("g", "g.example"), lead("b", "b.example")])}]
        labels = scorecard.labels_of([("m", "g", "meeting"), ("m", "b", "bad_fit")], marked)
        return scorecard.build([{"id": "n", "status": "done", "result": result([], rejected)}], labels)["cases"][wanted]

    # a good company: any judgement against it is a loss; running out of goal or money, or the seller's own exclusion
    # list, is no judgement
    for code in ("failed_hard_criterion", "unresolvable_entity"):
        assert judged([gone("g.example", code)], scorecard.GOOD) == {case("g.example"): False}, code
    assert judged([gone("g.example", "not_attempted"), gone("g.example", "duplicate")], scorecard.GOOD) == {}
    assert judged([gone("g.example", "excluded_by_seller")], scorecard.GOOD) == {}
    # a bad one: only a criterion's rejection is credit — never an exclusion list, never a site that was down
    assert judged([gone("b.example", "failed_hard_criterion")], scorecard.BAD) == {case("b.example"): True}
    for code in ("excluded_by_seller", "unresolvable_entity", "not_attempted"):
        assert judged([gone("b.example", code)], scorecard.BAD) == {}, code


def test_a_scorecard_holds_no_company_name_or_domain():
    text = json.dumps(built())
    assert "Verkstad" not in text and "a.example" not in text and "Anna" not in text


def test_outcome_classes_per_company():
    classes = scorecard.outcome_classes(RUN_1["result"])
    assert classes["a.example"] == "delivered" and classes["b.example"] == "delivered"
    assert classes["d.example"] == "rejected:failed_hard_criterion" and classes["e.example"] == "rejected:not_attempted"
    twice = result([], [gone("x.example", "duplicate"), gone("x.example", "failed_hard_criterion")])
    assert scorecard.outcome_classes(twice) == {"x.example": "rejected:failed_hard_criterion"}


def test_a_stored_result_of_an_odd_shape_costs_only_what_is_odd():
    odd = {"leads": [1, "x", None, {"company": "no", "criteria": 7, "signals": {}, "confidence": "high", "rank": None}],
           "rejected": "none", "total_cost_eur": "free", "elapsed_seconds": None, "costs": [3]}
    m = scorecard.build([{"id": "o", "status": "done", "result": odd}])["metrics"]
    assert m["leads_per_run"]["value"] == 1.0 and m["cost_per_run_eur"]["value"] == 0.0


# ── a liverun report, and what a file holds ──────────────────────────────────

def a_store(path: Path, runs: tuple = (RUN_1, RUN_2, RUN_3), marks: list = MARKS) -> Store:
    store = Store(path)
    for run in runs:
        store.create_run(run["id"], "seller.example", {})
        store.update_run(run["id"], status=run["status"], result_json=run["result"], goal_json=run.get("goal"))
    for run_id, lead_id, mark in marks:
        store.set_outcome(run_id, lead_id, mark)
    return store


def test_a_liverun_report_gives_cost_time_and_yield_and_can_never_pass_the_default_gates(tmp_path):
    report = liverun.report(a_store(tmp_path / "w.sqlite3"))
    card = scorecard.load(json.loads(json.dumps(report)))
    m = card["metrics"]
    assert m["cost_per_run_eur"] == {"kind": "mean", "value": 1.5, "n": 2, "sd": None}
    assert m["median_minutes_per_run"]["value"] == 1.5 and m["cost_per_qualifying_eur"]["value"] == 1.5
    assert "precision_at_10" not in m and card["cases"] == {scorecard.GOOD: {}, scorecard.BAD: {}}
    assert ratchet(card, card).outcome == "too_few_to_tell"
    dearer = scorecard.load({**report, "total_cost_eur": 9.0})
    gate = {"cost_per_run_eur": {"direction": "lower", "tolerance": 0.05, "relative": True, "min_n": 2}}
    assert ratchet(card, dearer, gate).outcome == "regressed"


def test_a_file_is_a_scorecard_a_report_or_a_result_and_nothing_else():
    card = built()
    assert scorecard.load(card) is card
    assert scorecard.load(RUN_1["result"])["metrics"]["leads_per_run"]["value"] == 3.0
    for wrong in ({}, [], "x", {"kind": "scorecard", "schema": 99, "metrics": {}}, {"leads": []}):
        with pytest.raises(ValueError):
            scorecard.load(wrong)


# ── reading a workspace without writing to it ────────────────────────────────

def tables(path: Path) -> set[str]:
    with sqlite3.connect(path) as conn:
        return {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}


def test_the_new_commands_read_a_workspace_and_leave_it_byte_for_byte(tmp_path, capsys):
    path = tmp_path / "w.sqlite3"
    store = a_store(path)
    store.add_event("r1", "system_one.decision", "d", {"seam": "qualify.operating_screen", "verdict": "operating"})
    store.close()
    before, names = path.read_bytes(), tables(path)
    for command in (["scorecard", str(path)], ["criteria", str(path)], ["jev", str(path)]):
        assert evalkit_main(command) == 0, command
        json.loads(capsys.readouterr().out)
    assert path.read_bytes() == before and tables(path) == names
    conn = dbread.open_readonly(path)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM runs")
    conn.close()


def test_the_scorecard_command_scores_the_runs_asked_for_with_every_mark_of_the_workspace(tmp_path, capsys):
    a_store(tmp_path / "w.sqlite3")
    out = tmp_path / "after.json"
    # r2 carries no mark of its own: what the seller said on r1 about the same companies labels it
    assert evalkit_main(["scorecard", str(tmp_path / "w.sqlite3"), "--run-id", "r2", "--out", str(out)]) == 0
    card = json.loads(out.read_text())
    assert card["source"]["runs"] == 1 and card["metrics"]["precision_at_10"]["n"] == 1
    seller = "seller.example"
    assert card["cases"] == {scorecard.GOOD: {case("a.example", seller): True},
                             scorecard.BAD: {case("b.example", seller): True}}
    assert card["source"]["manifest"] == "of the code that built the card"
    assert card["manifest"]["prompts"]["company.assess"] and stat.S_IMODE(os.stat(out).st_mode) == 0o600
    with pytest.raises(SystemExit) as refused:
        evalkit_main(["scorecard", str(tmp_path / "w.sqlite3"), "--out", str(out)])         # never overwritten
    assert refused.value.code == 2 and json.loads(out.read_text())["source"]["runs"] == 1


def test_a_card_of_old_runs_can_carry_the_manifest_recorded_when_they_were_made(tmp_path, capsys):
    a_store(tmp_path / "w.sqlite3")
    recorded = {"git_head": "a" * 40, "confidence_version": "confidence-v0", "prompts": {"company.assess": "0" * 16},
                "models": {"strong": "s", "fast": "f"}}
    (tmp_path / "then.json").write_text(json.dumps(recorded))
    assert evalkit_main(["scorecard", str(tmp_path / "w.sqlite3"), "--manifest", str(tmp_path / "then.json")]) == 0
    card = json.loads(capsys.readouterr().out)
    assert card["manifest"] == recorded and card["source"]["manifest"] == "recorded"
    (tmp_path / "bad.json").write_text("[1]")
    with pytest.raises(SystemExit) as refused:
        evalkit_main(["scorecard", str(tmp_path / "w.sqlite3"), "--manifest", str(tmp_path / "bad.json")])
    assert refused.value.code == 2


@pytest.mark.parametrize("args, said", [
    (["scorecard", "missing.sqlite3"], "no store at"), (["criteria", "not-a-db.txt"], "could not be read"),
    (["jev", "other.sqlite3"], "not a Phiuto workspace"), (["scorecard", "w.sqlite3", "--run-id", "nope"], "nope"),
    (["scorecard", "w.sqlite3", "--k", "0"], "--k"),
])
def test_a_wrong_path_or_run_is_a_usage_error(tmp_path, capsys, monkeypatch, args, said):
    monkeypatch.chdir(tmp_path)
    a_store(tmp_path / "w.sqlite3")
    (tmp_path / "not-a-db.txt").write_text("hello, this is not a database at all, only some text\n")
    with sqlite3.connect(tmp_path / "other.sqlite3") as conn:
        conn.execute("CREATE TABLE t (x)")
    with pytest.raises(SystemExit) as refused:
        evalkit_main(args)
    assert refused.value.code == 2 and said in capsys.readouterr().err


def test_the_mark_history_is_read_where_the_database_has_it(tmp_path):
    path = tmp_path / "w.sqlite3"
    store = a_store(path, marks=[("r1", "L3", "won")])
    store.close()
    with sqlite3.connect(path) as conn:
        assert [m[2] for m in dbread.marks(conn_rows(conn))] == ["won"]                    # an empty history: the marks
        conn.executemany("INSERT INTO mark_events (run_id, lead_id, mark, ts) VALUES (?,?,?,?)", [
            ("r1", "L1", "meeting", "2026-01-01T10:00:00+00:00"), ("r1", "L1", "lost", "2026-02-01T10:00:00+00:00"),
            ("r1", "L3", "replied", "2000-01-01T00:00:00+00:00")])
        rows = dbread.marks(conn_rows(conn))
        conn.execute("DROP TABLE mark_events")                                             # written before the history
        assert dbread.marks(conn_rows(conn)) == [("r1", "L3", "won")]
    # the history's own order, and the current mark of a lead the history holds only an older one of
    assert rows == [("r1", "L1", "meeting"), ("r1", "L1", "lost"), ("r1", "L3", "replied"), ("r1", "L3", "won")]
    assert scorecard.lead_marks(rows)[("r1", "L1")].company_fit is True                   # "lost" kept the meeting


def test_a_mark_the_seller_took_back_is_no_label(tmp_path, settings):
    """Through the code that writes marks (``marks.record``, ``marks.withdraw``), not through rows made up here."""
    from phiuto import marks
    path = tmp_path / "w.sqlite3"
    store = a_store(path, marks=[])
    marks.record(store, settings, "r1", "L1", "meeting")
    marks.record(store, settings, "r1", "L2", "bad_fit", reason="too_small")
    assert marks.withdraw(store, settings, "r1", "L1")
    store.close()
    with sqlite3.connect(path) as conn:
        rows = dbread.marks(conn_rows(conn))
    assert ("r1", "L1", marks.WITHDRAWN) in rows
    held = scorecard.lead_marks(rows)
    assert ("r1", "L1") not in held and held[("r1", "L2")].company_fit is False


def test_the_marks_are_read_by_id_as_the_app_reads_them_when_the_clock_stepped_back(tmp_path, settings, monkeypatch):
    from phiuto import marks
    from phiuto import store as store_module
    path = tmp_path / "w.sqlite3"
    store = a_store(path, marks=[])
    stamps = iter(["2026-12-25T12:00:05+00:00"] * 2 + ["2026-12-25T12:00:01+00:00"] * 2)
    monkeypatch.setattr(marks, "now_iso", lambda: next(stamps))
    monkeypatch.setattr(store_module, "now_iso", lambda: next(stamps))
    marks.record(store, settings, "r1", "L1", "good_fit")
    marks.record(store, settings, "r1", "L1", "bad_fit")
    store.close()
    with sqlite3.connect(path) as conn:
        assert scorecard.lead_marks(dbread.marks(conn_rows(conn)))[("r1", "L1")].company_fit is False


def test_calibration_keeps_the_judgement_a_later_contacted_said_nothing_about(tmp_path, settings, capsys, monkeypatch):
    from dataclasses import replace

    from phiuto import marks
    store = a_store(tmp_path / settings.db_path.name, marks=[])
    for lead_id, mark in (("L1", "meeting"), ("L1", "contact"), ("L2", "bad_fit"), ("L2", "lost"), ("L3", "good_fit")):
        marks.record(store, settings, "r1", lead_id, mark)
    marks.withdraw(store, settings, "r1", "L3")
    store.close()
    reader = dbread.ReadOnlyStore(tmp_path / settings.db_path.name)
    assert sorted(reader.calibration_pairs("company_fit")) == [(0.7, False), (0.9, True)]
    assert reader.calibration_pairs("person_identification") == [(0.8, True)]
    reader.close()
    monkeypatch.setattr("phiuto.evalkit.__main__.get_settings", lambda: replace(settings, data_dir=tmp_path))
    assert evalkit_main(["calibration"]) == 0
    assert json.loads(capsys.readouterr().out)["company_fit"]["n"] == 2


def test_a_labelled_company_a_run_turned_away_unjudged_cannot_be_told():
    good = {"id": "L1", "company": {"domain": "good.example", "name": "Good AB"}, "criteria": [], "signals": []}
    first = {"id": "r1", "status": "done", "seller": "s.example", "result": {"leads": [good], "rejected": []}}
    labels = scorecard.labels_of([("r1", "L1", "meeting")], [first])
    before = scorecard.build([first], labels)
    assert before["unjudged"] == []
    for code in ("excluded_by_seller", "already_delivered", "already_known"):
        later = {"id": "r2", "status": "done", "seller": "s.example", "result": result([], [gone("good.example", code)])}
        after = scorecard.build([later], labels)
        assert after["cases"][scorecard.GOOD] == {} and after["unjudged"] == [case("good.example", "s.example")], code
        verdict = ratchet(before, after)
        assert verdict.outcome != "regressed" and verdict.gates[0].status == "missing", code
        # another run of the same card did judge it: the card has an answer
        assert scorecard.build([first, later], labels)["unjudged"] == []
    missed = {"id": "r3", "status": "done", "seller": "s.example", "result": result([], [])}
    assert ratchet(before, scorecard.build([missed], labels)).outcome == "regressed"


def test_a_company_the_workspace_already_knew_is_no_case_of_the_run_that_turned_it_away():
    """The memory turns a company away before anything judges it (docs/adr/0024): a company the seller called good and
    a later run skipped for that reason was not missed by that run."""
    lead = {"id": "L1", "company": {"domain": "good.example", "name": "Good AB"}, "criteria": [], "signals": []}
    first = {"id": "r1", "status": "done", "seller": "seller.example", "goal": None,
             "result": {"leads": [lead], "rejected": []}}
    for code, counted in (("already_delivered", False), ("already_known", False), ("failed_hard_criterion", True)):
        later = {"id": "r2", "status": "done", "seller": "seller.example", "goal": None, "result": {"leads": [], "rejected": [
            {"domain": "good.example", "company_name": "Good AB", "reason_code": code, "reason": ""}]}}
        labels = scorecard.labels_of([("r1", "L1", "meeting")], [first, later])
        card = scorecard.build([later], labels)
        assert bool(card["cases"][scorecard.GOOD]) is counted, code


def conn_rows(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.row_factory = sqlite3.Row
    return conn


def test_compare_exits_by_the_verdict(tmp_path, capsys):
    def written(name: str, data: object) -> str:
        (tmp_path / name).write_text(json.dumps(data))
        return str(tmp_path / name)

    before = {"kind": "scorecard", "schema": scorecard.SCHEMA, "manifest": versions.manifest(), "cases": {},
              "labels": {"companies": {}, "leads": {}},
              "metrics": {"precision": {"kind": "rate", "value": 0.8, "k": 40, "n": 50}}}
    better = {**before, "metrics": {"precision": {"kind": "rate", "value": 0.96, "k": 48, "n": 50}},
              "manifest": {**before["manifest"], "prompts": {**before["manifest"]["prompts"], "company.assess": "0" * 16}}}
    worse = {**before, "metrics": {"precision": {"kind": "rate", "value": 0.4, "k": 20, "n": 50}}}
    gates = written("gates.json", {"precision": {"direction": "higher", "tolerance": 0.02}})
    a, b, c = written("a.json", before), written("b.json", better), written("c.json", worse)

    assert evalkit_main(["compare", a, b, "--gates", gates, "--stage", "shadow"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert (out["verdict"]["outcome"], out["verdict"]["stage"]) == ("pass", "canary")
    assert out["manifest_difference"]["prompts_changed"] == ["company.assess"]
    assert out["before"]["metrics"]["precision"]["k"] == 40 and out["gates"]["precision"]["tolerance"] == 0.02
    assert evalkit_main(["compare", a, c, "--gates", gates]) == 1
    assert evalkit_main(["compare", a, a, "--gates", gates]) == 3                          # nothing got better
    assert evalkit_main(["compare", a, b]) == 3                                            # default gates: too few
    capsys.readouterr()
    deep = tmp_path / "deep.json"
    deep.write_text("[" * 200_000 + "]" * 200_000)          # nested deeper than a JSON reader goes
    # a number no float holds: whatever a file makes the comparison fail on, it is never "regressed"
    huge = written("huge.json", {**before, "metrics": {"precision": {"kind": "rate", "value": 10 ** 400}}})
    for wrong in (["compare", a, str(deep)], ["compare", str(deep), a], ["compare", a, b, "--gates", str(deep)],
                  ["compare", a, huge, "--gates", gates],
                  ["compare", a, written("d.json", {"x": 1})], ["compare", a, str(tmp_path / "none.json")],
                  ["compare", a, b, "--gates", written("g.json", {"precision": {"direction": "up"}})],
                  ["compare", a, b, "--gates", written("h.json", [])],
                  ["compare", a, written("e.json", {**before, "cases": {}, "metrics": []})]):
        with pytest.raises(SystemExit) as refused:
            evalkit_main(wrong)
        assert refused.value.code == 2, wrong


# ── criteria, calibration, Jev ───────────────────────────────────────────────

SECTOR, OWN = "Operates in one of these sectors: Manufacturing", "Runs its own production sites"
GOAL = {"criteria": [{"id": "C-sector", "text": SECTOR, "kind": "hard"}, {"id": "C-q1", "text": OWN, "kind": "hard"},
                     {"id": "C-d1", "text": "Is NOT this kind of company: firms like Konkurrent AB", "kind": "hard"}]}


def test_the_criteria_report_counts_who_rejected_who_could_not_be_decided_and_who_was_later_bad_fit():
    run = {"id": "r", "status": "done", "goal": GOAL, "result": result(
        [lead("a", "a.example", person=0.6, criteria_=[criterion("C-q1", "pass", OWN), criterion("C-sector", "undecidable", SECTOR)]),
         lead("b", "b.example", fit=0.65, criteria_=[criterion("C-q1", "pass", OWN), criterion("C-sector", "pass", SECTOR)])],
        [gone("c.example", "failed_hard_criterion", f"{OWN} — they import everything"),
         gone("d.example", "failed_hard_criterion", f"{SECTOR} — a consultancy"),
         gone("e.example", "failed_hard_criterion", "a wording no criterion of the goal begins"),
         gone("f.example", "unresolvable_entity")])}
    labels = scorecard.labels_of([("r", "a", "meeting"), ("r", "b", "bad_fit")], [run])
    report = criteria.report([run, {"id": "s", "result": None}], labels)
    rows = {row["criterion"]: row for row in report["criteria"]}
    q1, sector = rows["C-q1"], rows["C-sector"]
    assert (q1["family"], q1["decided_rejections"], q1["pass"], q1["passed_and_marked"], q1["passed_then_bad_fit"]) \
        == ("attribute", 1, 2, 2, 1)
    assert q1["bad_fit_rate"] == 0.5 and q1["too_few"] and q1["bad_fit_wilson_95"][0] < 0.5 < q1["bad_fit_wilson_95"][1]
    assert (sector["decided_rejections"], sector["undecidable"], sector["undecidable_share"], sector["passed_then_bad_fit"]) \
        == (1, 1, 0.5, 1)
    assert report["rejections_not_attributed"] == 1 and report["runs"] == 1 and report["runs_without_result"] == 1
    assert report["rejections_by_reason"] == {"failed_hard_criterion": 3, "unresolvable_entity": 1}
    fit = report["confidence"]["company_fit"]
    assert fit["n"] == 2 and fit["too_few"] and [b["observed_rate"] for b in fit["bands"]] == [0.0, 1.0]
    assert report["confidence"]["person_identification"]["n"] == 1                        # only where a person was named
    text = json.dumps(report)
    for private in ("Konkurrent", "production sites", "a.example", "Verkstad", "consultancy", "Anna"):
        assert private not in text, private


def test_two_wordings_of_one_criterion_id_are_two_rows():
    runs = [{"id": i, "goal": GOAL, "result": result([lead("a", "a.example", criteria_=[criterion("C-q1", "pass", text)])])}
            for i, text in (("x", OWN), ("y", "Has a warehouse"))]
    rows = criteria.report(runs, scorecard.Labels())["criteria"]
    assert [r["criterion"] for r in rows] == ["C-q1", "C-q1"] and len({r["wording"] for r in rows}) == 2


def test_the_jev_report_counts_verdicts_per_seam_and_model_and_reads_no_target():
    events = [{"seam": "qualify.operating_screen", "model": "jev-1", "verdict": "operating", "confidence": 0.9,
               "target": "a.example"}] * 2
    events += [{"seam": "qualify.operating_screen", "model": "jev-1", "verdict": "rejected", "confidence": 0.95},
               {"seam": "qualify.operating_screen", "model": "jev-2", "verdict": "operating"},
               {"seam": "signals.urgency", "verdict": "score 0.53", "confidence": 0.3, "target": "Ekstrom mandate"},
               {"seam": "signals.urgency", "verdict": "score 0.91", "confidence": 1.0},
               {"seam": "people.role_choice", "verdict": "Sustainability at Konkurrent AB"},
               {"seam": "made up <seam>", "verdict": "see https://a.example"}]
    report = jevreport.report(events)
    cells = {(c["seam"], c["model"]): c for c in report["seams"]}
    screen = cells[("qualify.operating_screen", "jev-1")]
    assert screen["n"] == 3 and screen["verdicts"]["operating"] == {"n": 2, "share": 0.6667}
    assert screen["confidence"]["bins_of_a_fifth"] == [0, 0, 0, 0, 3]
    assert cells[("qualify.operating_screen", "jev-2")]["confidence"] == {"n": 0, "mean": None, "bins_of_a_fifth": [0] * 5}
    assert cells[("signals.urgency", "not recorded")]["verdicts"] == {"score #": {"n": 2, "share": 1.0}}
    assert list(cells[("people.role_choice", "not recorded")]["verdicts"]) == ["chosen"]
    assert list(cells[("unknown", "not recorded")]["verdicts"]) == ["unreadable"]
    text = json.dumps(report)
    assert "a.example" not in text and "Ekstrom" not in text and "Konkurrent" not in text and report["decisions"] == 8


# ── the manifest names every prompt ──────────────────────────────────────────

def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def test_every_seam_the_package_calls_has_a_prompt_hash_in_the_manifest():
    """The seams are read off the source (``tests/test_offline_seams.py``), so a new one cannot be forgotten."""
    named = {seam for seams in _seams().values() for seam in seams}
    missing = named - set(versions.manifest()["prompts"])
    assert not missing, f"add their prompts to phiuto/evalkit/versions.py: {sorted(missing)}"


def test_every_system_prompt_of_the_package_is_hashed():
    """A second prompt for a seam that already has one (a variant) is not caught by the seam names: every module-level
    ``*_SYSTEM`` constant must be among the hashes."""
    hashed = set(versions.manifest()["prompts"].values())
    missing = []
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = [t.id for node in tree.body if isinstance(node, ast.Assign) for t in node.targets
                 if isinstance(t, ast.Name) and (t.id == "SYSTEM" or t.id.endswith("_SYSTEM"))]
        if names:
            module = importlib.import_module(".".join(("phiuto", *path.relative_to(PACKAGE).with_suffix("").parts)))
            missing += [f"{module.__name__}.{name}" for name in names if digest(getattr(module, name)) not in hashed]
    assert not missing, f"add them to phiuto/evalkit/versions.py: {sorted(missing)}"


def test_the_prompts_that_decide_the_target_and_the_wording_are_hashed_and_a_change_shows(monkeypatch):
    from phiuto import deliver, understand
    before = versions.manifest()
    for name, text in (("product.model", understand._SYSTEM), ("product.model.documents", understand._DOCUMENTS_NOTE),
                       ("product.model.lost_deals", understand._LOST_DEALS_NOTE),
                       ("approach.draft.company", deliver._COMPANY_APPROACH_SYSTEM),
                       ("approach.draft.playbook_rule", deliver._PLAYBOOK_RULE)):
        assert before["prompts"][name] == digest(text), name
    monkeypatch.setattr(understand, "_SYSTEM", understand._SYSTEM + " Be brief.")
    after = versions.manifest()
    assert versions.difference(before, after) == {"known": True, "prompts_changed": ["product.model"],
                                                  "prompts_added": [], "prompts_removed": []}
    assert versions.difference(None, after) == {"known": False}


def test_the_manifest_names_the_commit_of_a_linked_worktree_not_of_the_checkout_around_it(tmp_path):
    main = tmp_path / "repo" / ".git"
    (main / "worktrees" / "w").mkdir(parents=True)
    (main / "refs" / "heads").mkdir(parents=True)
    (main / "HEAD").write_text("ref: refs/heads/main\n")
    (main / "refs" / "heads" / "main").write_text("1" * 40 + "\n")
    (main / "packed-refs").write_text("# pack-refs\n" + "2" * 40 + " refs/heads/side\n")
    (main / "worktrees" / "w" / "HEAD").write_text("ref: refs/heads/side\n")
    (main / "worktrees" / "w" / "commondir").write_text("../..\n")
    tree = tmp_path / "repo" / "trees" / "w"                                   # inside the main checkout, as here
    (tree / "backend").mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {main / 'worktrees' / 'w'}\n")
    assert versions._git_head(tree / "backend") == "2" * 40
    assert versions._git_head(tmp_path / "repo") == "1" * 40
    (tree / ".git").write_text("something else\n")
    assert versions._git_head(tree) == "unknown"


# ── marks made between two cards are not a difference between the runs ────────

SIX = [{"id": f"r{r}", "status": "done", "seller": "seller.example", "result": result(
    [lead(f"l{r}-{i}", f"c{r}-{i}.example", i + 1) for i in range(10)])} for r in range(6)]
EVERY = [(run["id"], made["id"], "meeting") for run in SIX for made in run["result"]["leads"]]
MONDAY = [m for n, m in enumerate(EVERY) if n % 10 < 6]          # 36 marks when the baseline was carded
FRIDAY = [m for n, m in enumerate(EVERY) if n % 10 < 7]          # six more by the time of the second card


def compared(tmp_path, capsys, before: dict, after: dict, *args: str) -> tuple[int, dict]:
    for name, card in (("before", before), ("after", after)):
        (tmp_path / f"{name}.json").write_text(json.dumps(card))
    code = evalkit_main(["compare", str(tmp_path / "before.json"), str(tmp_path / "after.json"), *args])
    return code, json.loads(capsys.readouterr().out)["verdict"]


def carded(runs: list, marks: list, all_runs: list | None = None) -> dict:
    return scorecard.build(runs, scorecard.labels_of(marks, all_runs or runs))


@pytest.mark.parametrize("later", [
    FRIDAY,                                                                      # more companies marked as fitting
    MONDAY + [(run, made, "bad_fit") for run, made, _ in FRIDAY if (run, made, "meeting") not in MONDAY],
    MONDAY + [(run, made, "wrong_person") for run, made, _ in EVERY[:6]],        # and more said about the people
])
def test_identical_runs_never_differ_because_more_was_marked_in_between(tmp_path, capsys, later):
    code, verdict = compared(tmp_path, capsys, carded(SIX, MONDAY), carded(SIX, later))

    assert (code, verdict["outcome"]) == (3, "too_few_to_tell")
    assert not {g["status"] for g in verdict["gates"]} & {"improved", "regressed"}
    assert "different marks" in verdict["note"] and "labelled differently" in verdict["note"]
    assert {g["status"] for g in verdict["gates"] if g["gate"] in ("good_delivered", "precision_at_10")} == {"missing"}


def test_two_cards_of_the_same_marks_still_show_a_real_gain(tmp_path, capsys):
    wanted = [lead(f"g{i}", f"good{i}.example", i + 1) for i in range(36)]
    older = {"id": "old", "status": "done", "result": result(wanted[:30], [gone(f"good{i}.example", "failed_hard_criterion")
                                                                           for i in range(30, 36)])}
    newer = {"id": "new", "status": "done", "result": result(wanted)}
    marks = [("new", made["id"], "meeting") for made in wanted]
    gates = tmp_path / "gates.json"
    gates.write_text(json.dumps({"good_delivered": {"direction": "higher", "paired": True, "absent_wrong": True}}))

    code, verdict = compared(tmp_path, capsys, carded([older], marks, [older, newer]),
                             carded([newer], marks, [older, newer]), "--gates", str(gates))

    assert (code, verdict["outcome"], verdict["note"]) == (0, "pass", "")
    assert "6 case(s) gained, 0 lost, of 36" in verdict["gates"][0]["detail"]


def test_a_label_that_changed_between_two_cards_is_not_used(tmp_path, capsys):
    changed = MONDAY[:-1] + [(*MONDAY[-1][:2], "bad_fit")]                       # fitting on Monday, a bad fit later
    code, verdict = compared(tmp_path, capsys, carded(SIX, MONDAY), carded(SIX, changed))
    assert code == 3 and "1 company" in verdict["note"]
    assert {g["status"] for g in verdict["gates"] if g["gate"] in ("good_delivered", "bad_kept_out")} == {"missing"}


def test_marks_that_cannot_move_a_number_leave_two_cards_comparable(tmp_path, capsys):
    other = {"id": "o", "status": "done", "seller": "paint.example", "result": result([lead("p", "c0-9.example")])}
    later = MONDAY + [("r0", "l0-8", "contact"), ("o", "p", "bad_fit")]        # no label, and another seller's company
    code, verdict = compared(tmp_path, capsys, carded(SIX, MONDAY), carded(SIX, later, [*SIX, other]))
    assert (code, verdict["note"]) == (3, "")
    assert next(g for g in verdict["gates"] if g["gate"] == "good_delivered")["status"] == "held"


def test_a_cost_that_rose_still_blocks_when_the_marks_differ(tmp_path, capsys):
    """Cost, time and yield do not rest on marks, and a check for "nothing got worse" reads everything but exit 1."""
    dearer = [{**run, "result": {**run["result"], "total_cost_eur": 3.0}} for run in SIX]
    code, verdict = compared(tmp_path, capsys, carded(SIX, MONDAY), carded(dearer, FRIDAY))
    assert (code, verdict["outcome"]) == (1, "regressed") and "different marks" in verdict["note"]
    assert {g["gate"] for g in verdict["gates"] if g["status"] == "regressed"} \
        == {"cost_per_run_eur", "cost_per_qualifying_eur"}


def test_a_card_that_does_not_say_which_marks_it_was_built_with_is_refused(tmp_path, capsys):
    new = carded(SIX, MONDAY)
    old = {key: value for key, value in new.items() if key != "labels"} | {"schema": 1}
    for unusable in (old, {**old, "schema": scorecard.SCHEMA}, {**new, "labels": {"companies": []}}):
        (tmp_path / "old.json").write_text(json.dumps(unusable))
        (tmp_path / "new.json").write_text(json.dumps(new))
        with pytest.raises(SystemExit) as refused:
            evalkit_main(["compare", str(tmp_path / "old.json"), str(tmp_path / "new.json")])
        assert refused.value.code == 2 and "build both cards again" in capsys.readouterr().err
