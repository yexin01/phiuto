"""The live-run kit (docs/NEXT-STEPS-PLAN-2026-10-06.md, track A): the label sheet, the run report and the scorer, over a
store holding hand-built finished runs. No network, no key."""

from __future__ import annotations

import csv
import json
import os
import stat

import pytest

from phiuto.config import USD_TO_EUR
from phiuto.evalkit import liverun
from phiuto.evalkit.__main__ import main as evalkit_main
from phiuto.store import Store


def _lead(i: int, status: str = "qualifying") -> dict:
    return {"id": f"L{i}", "status": status, "company": {"name": f"Verkstad {i} AB", "domain": f"v{i}.example", "orgnr": f"55612345{i:02d}"},
            "person": {"name": f"Anna Test{i}", "title": "VD", "evidence": [{"url": f"https://v{i}.example/team"}],
                       "contact_route": {"kind": "email", "value": "x@v.example", "evidence": {"url": f"https://v{i}.example/kontakt"}}},
            "why": ["fits", "hires", "grows"]}


def _store(tmp_path, runs: list[tuple[str, str, dict]]) -> Store:
    store = Store(tmp_path / "phiuto.sqlite3")
    for run_id, status, result in runs:
        store.create_run(run_id, "seller.example", {})
        store.update_run(run_id, status=status, result_json=result)
    return store


def _result(cost: float, secs: float, leads: int, rejected: int = 0, qualifying: int | None = None) -> dict:
    qualifying = leads if qualifying is None else qualifying
    return {"leads": [_lead(i, "qualifying" if i < qualifying else "unreachable") for i in range(leads)],
            "rejected": [{"company_name": f"Gone {i} AB", "domain": f"g{i}.example", "reason_code": "excluded", "reason": "no"} for i in range(rejected)],
            "total_cost_eur": cost, "elapsed_seconds": secs, "fetches": 40, "blocked": 2,
            "costs": [{"seam": "seed.search", "model": "gpt-6.1-sol", "calls": 2, "input_tokens": 100, "cached_tokens": 0,
                       "output_tokens": 50, "searches": 3, "est_eur": cost / 2}]}


@pytest.fixture
def store(tmp_path):
    return _store(tmp_path, [("r1", "done", _result(1.0, 60, 4, 6)), ("r2", "failed", _result(3.0, 120, 0, 0)),
                             ("r3", "done", _result(2.0, 90, 2, 3, qualifying=1))])


def test_the_sheet_has_every_delivered_lead_and_a_fixed_sample_of_the_rejected_set(store):
    rows = liverun.label_rows(store, rejected=4)
    leads = [r for r in rows if r["kind"] == "lead"]
    gone = [r for r in rows if r["kind"] == "rejected"]
    assert len(leads) == 6 and len(gone) == 4
    assert leads[0]["route_evidence_url"].endswith("/kontakt") and "x@v.example" not in json.dumps(rows)   # a route's VALUE is not copied
    assert all(r[d] == "" for r in rows for d in liverun.DIALS)
    assert [r["domain"] for r in liverun.label_rows(store, rejected=4) if r["kind"] == "rejected"] == [r["domain"] for r in gone]
    assert liverun.label_rows(store, ["r2"]) == []                                                       # a run with no leads adds none


def test_the_sheet_is_created_owner_only_with_a_bom_and_never_overwritten(store, tmp_path):
    path = tmp_path / "out" / "sheet.csv"
    assert liverun.write_sheet(liverun.label_rows(store), path) == 6
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and path.read_bytes().startswith(b"\xef\xbb\xbf")
    with pytest.raises(FileExistsError):
        liverun.write_sheet([], path)
    assert [r["company"] for r in liverun.read_sheet(path)][0] == "Verkstad 0 AB"


def test_the_report_keeps_failed_runs_in_and_states_n_with_every_figure(store):
    r = liverun.report(store)
    assert r["runs"] == 3 and r["by_status"] == {"done": 2, "failed": 1}
    assert r["cost_eur"] == {"n": 3, "median": 2.0, "p90": 2.8, "max": 3.0} and r["total_cost_eur"] == 6.0
    assert r["qualifying_leads_total"] == 5 and r["cost_per_qualifying_lead_eur"] == 1.2
    assert r["seams"]["seed.search [gpt-6.1-sol]"]["calls"] == 6 and r["seams"]["seed.search [gpt-6.1-sol]"]["searches"] == 9


def test_the_report_says_when_the_meter_and_the_dashboard_drift(store):
    meter_usd = 6.0 / USD_TO_EUR
    near = liverun.report(store, dashboard_usd=meter_usd * 1.02)["meter_vs_dashboard"]
    far = liverun.report(store, dashboard_usd=meter_usd * 0.80)["meter_vs_dashboard"]
    assert near["blocks_next_step"] is False and far["blocks_next_step"] is True and far["drift"] > 0.05
    assert liverun.report(store, dashboard_usd=0.0)["meter_vs_dashboard"]["blocks_next_step"] is True       # no zero division


def _labelled(rows, fit, person):
    out = []
    for i, row in enumerate(rows):
        row = dict(row)
        if row["kind"] == "lead":
            row["company_fit"] = fit[i % len(fit)]
            row["person_correct"] = person[i % len(person)]
        else:
            row["company_fit"] = "n"
        out.append(row)
    return out


def test_the_score_gives_precision_with_an_interval_and_checks_the_gate_on_the_lower_bound(store):
    rows = liverun.label_rows(store, rejected=2)
    s = liverun.score([_labelled(rows, ["y"], ["y", "n"])])
    fit = s["dials"]["company_fit"]
    assert (fit["yes"], fit["no"], fit["n"]) == (6, 0, 6) and fit["rate"] == 1.0
    assert fit["wilson_95"][0] < 0.70 and fit["gate_met"] is False          # 6 of 6 still proves too little: the gate reads the lower bound
    assert s["dials"]["person_correct"]["n"] == 6 and "false_reject_rate (rejected sample, company_fit = y)" in s["dials"]


def test_two_labellers_count_only_where_they_agree_and_kappa_says_whether_to_trust_them(store):
    rows = liverun.label_rows(store)
    a = _labelled(rows, ["y", "y", "n"], ["y"])
    b = _labelled(rows, ["y", "y", "n"], ["y"])
    b[0]["company_fit"] = "n"                                                # one disagreement
    b[1]["person_correct"] = "na"                                            # n/a is no vote
    s = liverun.score([a, b])["dials"]["company_fit"]
    assert s["disputed"] == 1 and s["yes"] + s["no"] == 5 and s["kappa_n"] == 6
    assert liverun.score([a, a])["dials"]["company_fit"]["kappa"] == 1.0
    assert liverun.score([a, a])["dials"]["person_correct"]["n"] == 6


def test_blank_and_unknown_cells_are_unlabelled_not_wrong(store):
    s = liverun.score([liverun.label_rows(store)])["dials"]["company_fit"]
    assert s["n"] == 0 and s["unlabelled"] == 6 and "rate" not in s
    with pytest.raises(ValueError):
        liverun.score([])


def test_the_command_line_writes_a_sheet_reports_and_scores(store, tmp_path, capsys):
    data = tmp_path
    sheet = tmp_path / "sheet.csv"
    assert evalkit_main(["labels", str(sheet), "--data-dir", str(data), "--rejected", "2"]) == 0
    assert "8 row(s)" in capsys.readouterr().out
    with pytest.raises(SystemExit):                                          # never over an existing sheet
        evalkit_main(["labels", str(sheet), "--data-dir", str(data)])
    capsys.readouterr()
    assert evalkit_main(["liverun", "--data-dir", str(data), "--dashboard-usd", "6.5"]) == 0
    assert json.loads(capsys.readouterr().out)["runs"] == 3
    labelled = tmp_path / "labelled.csv"
    rows = liverun.read_sheet(sheet)
    with labelled.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=liverun.FIELDS)
        writer.writeheader()
        writer.writerows(_labelled(rows, ["y"], ["y"]))
    assert evalkit_main(["score", str(labelled)]) == 0
    assert json.loads(capsys.readouterr().out)["dials"]["company_fit"]["yes"] == 6


def test_a_failed_run_that_left_no_result_is_counted_and_the_cost_is_a_lower_bound(tmp_path):
    store = _store(tmp_path, [("ok1", "done", _result(1.0, 60, 2))])
    store.create_run("dead", "seller.example", {})
    store.update_run("dead", status="failed")                                   # ended before its first snapshot
    r = liverun.report(store)
    assert r["runs"] == 2 and r["by_status"] == {"done": 1, "failed": 1}
    assert r["runs_without_result"] == ["dead"] and r["cost_is_lower_bound"] is True
    assert r["cost_eur"]["n"] == 1                                              # only a run with a result has a cost to average
    assert liverun.report(_store(tmp_path / "x", [("ok2", "done", _result(1.0, 1, 1))]))["cost_is_lower_bound"] is False


def test_page_derived_cells_that_a_spreadsheet_would_run_are_written_defused_and_read_back_whole(tmp_path):
    result = _result(1.0, 60, 1, 1)
    result["leads"][0]["company"]["name"] = '=HYPERLINK("http://evil.example","x")'
    result["leads"][0]["why"] = ["@SUM(1+1)"]
    result["leads"][0]["person"]["name"] = "-2+3"
    result["rejected"][0]["company_name"] = "+cmd|' /C calc'!A0"
    store = _store(tmp_path, [("r1", "done", result)])
    path = tmp_path / "sheet.csv"
    liverun.write_sheet(liverun.label_rows(store, rejected=1), path)
    raw = path.read_text(encoding="utf-8-sig")
    assert '"=HYPERLINK' not in raw and "\n=" not in raw and ",=" not in raw and ",@SUM" not in raw and ",-2+3" not in raw
    assert ",'=HYPERLINK" in raw or "'=HYPERLINK" in raw
    back = liverun.read_sheet(path)
    assert back[0]["company"] == '=HYPERLINK("http://evil.example","x")' and back[0]["person"] == "-2+3"


def test_a_sheet_resaved_with_semicolons_is_read_and_one_that_is_not_a_sheet_is_refused(tmp_path):
    good = tmp_path / "semi.csv"
    good.write_text("kind;run_id;lead_id;domain;company_fit\nlead;r1;L1;v.example;y\n", encoding="utf-8")
    assert liverun.read_sheet(good)[0]["company_fit"] == "y"
    tabs = tmp_path / "tabs.csv"
    tabs.write_text("kind\trun_id\tlead_id\tdomain\tperson_correct\nlead\tr1\tL1\tv.example\tn\n", encoding="utf-8")
    assert liverun.read_sheet(tabs)[0]["person_correct"] == "n"
    bad = tmp_path / "bad.csv"
    bad.write_text("name,age\nx,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not a Phiuto label sheet"):
        liverun.read_sheet(bad)


def test_the_gate_counts_disputes_against_the_rate_and_needs_labellers_who_agree(store):
    rows = liverun.label_rows(store)
    a = _labelled(rows, ["y"], ["y"])
    b = _labelled(rows, ["y"], ["y"])
    for row in b[:3]:
        row["company_fit"] = "n"                                                # half the rows are disputed
    s = liverun.score([a, b])["dials"]["company_fit"]
    assert s["disputed"] == 3 and s["gate_met"] is False and s["wilson_95_with_disputed"] < s["wilson_95"][0]
    assert liverun.score([a, a])["dials"]["company_fit"]["wilson_95_with_disputed"] == liverun.score([a, a])["dials"]["company_fit"]["wilson_95"][0]


def test_a_row_one_labeller_filled_and_the_other_left_blank_is_not_agreed(store):
    rows = liverun.label_rows(store)
    a = _labelled(rows, ["y"], ["y"])
    b = _labelled(rows, ["y"], ["y"])
    for row in b[:2]:
        row["company_fit"] = ""
    s = liverun.score([a, b])["dials"]["company_fit"]
    assert s["yes"] == 4 and s["unlabelled"] == 2 and s["disputed"] == 0


def test_rejected_rows_without_a_domain_stay_distinct_and_unfinished_ones_are_not_sampled(tmp_path):
    result = _result(1.0, 1, 1, 0)
    result["rejected"] = [{"company_name": f"No Site {i} AB", "domain": "", "reason_code": "excluded", "reason": "no"} for i in range(3)]
    result["rejected"].append({"company_name": "Cut Off AB", "domain": "cut.example", "reason_code": "not_attempted", "reason": "budget"})
    store = _store(tmp_path, [("r1", "done", result)])
    rows = liverun.label_rows(store, rejected=10)
    gone = [r for r in rows if r["kind"] == "rejected"]
    assert sorted(r["company"] for r in gone) == ["No Site 0 AB", "No Site 1 AB", "No Site 2 AB"]     # the unfinished one is a gap, not a verdict
    for r in gone:
        r["company_fit"] = "n"
    s = liverun.score([gone])["dials"]["false_reject_rate (rejected sample, company_fit = y)"]
    assert s["n"] == 3 and s["yes"] == 0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, 0.0])
def test_a_dashboard_figure_that_is_not_a_positive_number_blocks_the_next_step(store, bad):
    assert liverun.report(store, dashboard_usd=bad)["meter_vs_dashboard"]["blocks_next_step"] is True


def _score_pair(directory, a: list[str], b: list[str], capsys) -> dict:
    """Two labellers' company_fit answers, one row each, scored by the command an operator runs."""
    directory.mkdir()
    paths = []
    for name, votes in (("a", a), ("b", b)):
        path = directory / f"{name}.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["kind", "run_id", "lead_id", "domain", "company_fit"])
            writer.writeheader()
            writer.writerows({"kind": "lead", "run_id": "r1", "lead_id": f"L{i}", "domain": f"c{i}.example", "company_fit": vote}
                             for i, vote in enumerate(votes))
        paths.append(str(path))
    assert evalkit_main(["score", *paths]) == 0
    return json.loads(capsys.readouterr().out)["dials"]["company_fit"]


def test_two_labellers_who_agree_on_a_near_unanimous_dial_are_trusted_despite_a_kappa_of_zero(tmp_path, capsys):
    """The kappa paradox (review 2026-10-06): one says all 50 fit, the other 49 of 50 — 98 % agreement — and kappa is 0.0,
    so the gate stayed shut while a worse pair passed. AC1 with the raw agreement trusts them; the gate still reads the
    Wilson LOWER bound, a disputed row counted against it."""
    from phiuto.evalkit.stats import wilson
    near = _score_pair(tmp_path / "near", ["y"] * 50, ["y"] * 49 + ["n"], capsys)
    assert (near["kappa"], near["kappa_trusted"], near["agreement"], near["ac1"]) == (0.0, False, 0.98, 0.9796)
    assert near["labels_trusted"] is True and near["gate_met"] is True
    assert near["wilson_95_with_disputed"] == round(wilson(49, 50)[0], 4) < near["wilson_95"][0]
    same = _score_pair(tmp_path / "same", ["y"] * 50, ["y"] * 50, capsys)                  # every label equal
    assert (same["kappa"], same["agreement"], same["ac1"], same["labels_trusted"], same["gate_met"]) == (1.0, 1.0, 1.0, True, True)


def test_two_labellers_who_really_disagree_are_not_trusted_and_the_gate_stays_shut(tmp_path, capsys):
    split = _score_pair(tmp_path / "split", ["y"] * 15 + ["y"] * 10 + ["n"] * 10 + ["n"] * 15,   # 25/25 each, 60 % agreed
                        ["y"] * 15 + ["n"] * 10 + ["y"] * 10 + ["n"] * 15, capsys)
    assert (split["kappa"], split["agreement"], split["ac1"], split["labels_trusted"]) == (0.2, 0.6, 0.2, False)
    assert split["gate_met"] is False
    # AC1 alone would pass this pair (0.85): it disagrees on 12 % of the rows, and the Wilson lower bound alone would
    # pass too (42 agreed fits of 50 judged) — the agreement condition is what keeps the gate shut
    loose = _score_pair(tmp_path / "loose", ["y"] * 42 + ["y"] * 3 + ["n"] * 3 + ["n"] * 2,
                        ["y"] * 42 + ["n"] * 3 + ["y"] * 3 + ["n"] * 2, capsys)
    assert loose["ac1"] >= 0.80 and loose["agreement"] == 0.88 and loose["kappa"] < 0.60
    assert loose["wilson_95_with_disputed"] >= 0.70 and loose["labels_trusted"] is False and loose["gate_met"] is False


def test_agreement_statistics_over_no_row_or_one_row_stay_safe(tmp_path, capsys):
    none = _score_pair(tmp_path / "none", ["y", "n"], ["", "na"], capsys)                   # nothing both answered
    assert none["n"] == 0 and not {"kappa", "ac1", "agreement", "labels_trusted"} & set(none)
    assert (none["gate_met"], none["rows_needed"]) == (False, 50)                # nothing judged: not met, and said so
    one = _score_pair(tmp_path / "one", ["y"], ["y"], capsys)
    assert (one["kappa"], one["ac1"], one["agreement"], one["labels_trusted"]) == (1.0, 1.0, 1.0, True)
    assert one["gate_met"] is False                                    # trusted, but 1 of 1 proves little: the lower bound
    apart = _score_pair(tmp_path / "apart", ["y"], ["n"], capsys)
    assert (apart["agreement"], apart["ac1"], apart["labels_trusted"], apart["n"]) == (0.0, -1.0, False, 0)


def test_the_kit_reads_every_run_however_many_the_store_holds(tmp_path, capsys):
    """It read list_runs(1000): past a thousand runs the oldest left every figure without a word, and --run-id for one of
    them answered runs: 0 (review 2026-10-06). 1005 finished runs, the oldest asked for by id, through the commands."""
    store = Store(tmp_path / "phiuto.sqlite3")
    for i in range(1005):
        store.create_run(f"run{i:04d}", "seller.example", {})
        store.update_run(f"run{i:04d}", status="done", result_json=_result(0.1, 10, 1))
    with store._lock:                                                   # noqa: SLF001 — the API offers no backdating
        store._db.execute("UPDATE runs SET created_at='2020-01-01T00:00:00+00:00' WHERE id='run0000'")
    store.close()
    assert evalkit_main(["liverun", "--data-dir", str(tmp_path)]) == 0
    everything = json.loads(capsys.readouterr().out)
    assert everything["runs"] == 1005 and everything["total_cost_eur"] == 100.5
    assert evalkit_main(["liverun", "--data-dir", str(tmp_path), "--run-id", "run0000"]) == 0
    oldest = json.loads(capsys.readouterr().out)
    assert oldest["runs"] == 1 and oldest["total_cost_eur"] == 0.1
    sheet = tmp_path / "oldest.csv"
    assert evalkit_main(["labels", str(sheet), "--data-dir", str(tmp_path), "--run-id", "run0000"]) == 0
    assert [row["run_id"] for row in liverun.read_sheet(sheet)] == ["run0000"]


_SHEET_HEADER = "kind,run_id,lead_id,domain,company_fit,notes\n"
_SHEET_ROWS = "".join(f"lead,r1,L{i},b{i}.example,{'y' if i % 2 else 'n'},ok\n" for i in range(2, 60))


def test_a_stray_quote_in_a_labelled_sheet_is_refused_by_score_not_read_as_one_row(tmp_path, capsys):
    """One labeller typed a quote mark at the start of a notes cell: a lenient parser read the quoted cell on through every
    row below it, and `score` reported n=1 out of 59 labelled rows without a word (review 2026-10-06)."""
    clean, typo = tmp_path / "clean.csv", tmp_path / "typo.csv"
    clean.write_text(_SHEET_HEADER + "lead,r1,L1,a.example,y,fine\n" + _SHEET_ROWS, encoding="utf-8")
    typo.write_text(_SHEET_HEADER + 'lead,r1,L1,a.example,y,"checked on site\n' + _SHEET_ROWS, encoding="utf-8")
    assert evalkit_main(["score", str(clean)]) == 0
    assert json.loads(capsys.readouterr().out)["dials"]["company_fit"]["n"] == 59
    with pytest.raises(SystemExit) as refused:
        evalkit_main(["score", str(typo)])
    out, err = capsys.readouterr()
    assert refused.value.code == 2 and out == "" and "Traceback" not in err
    assert "the row that starts on line 2 is not well-formed CSV" in err and "quote mark" in err


def test_a_cell_past_the_parsers_size_limit_is_refused_by_score_with_a_sentence(tmp_path, capsys):
    """csv raises its own Error, neither an OSError nor a ValueError, for a field over 128 KB: `score` died on a traceback."""
    big = tmp_path / "big.csv"
    big.write_text(_SHEET_HEADER + "lead,r1,L1,a.example,y,fine\n" + "lead,r1,L2,b.example,y," + "x" * 200_000 + "\n",
                   encoding="utf-8")
    with pytest.raises(SystemExit) as refused:
        evalkit_main(["score", str(big)])
    err = capsys.readouterr().err
    assert refused.value.code == 2 and "Traceback" not in err
    assert "the row that starts on line 3 is not well-formed CSV (field larger than field limit" in err


# ── review 2026-10-07 ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_run_id_that_is_unknown_or_unfinished_is_named_and_refused_never_dropped(store, tmp_path, capsys):
    """`labels --run-id aaaaaaaaaaab` printed "wrote 0 row(s)" and exit 0, and `liverun` answered "runs": 0: a mistyped or
    unfinished id was dropped without a word. Each command names every such id and exits 2, writing nothing; the functions
    behind them raise."""
    store.create_run("r4", "seller.example", {})                              # queued: not finished
    sheet = tmp_path / "sheet.csv"
    for argv, named in ((["labels", str(sheet), "--run-id", "r1", "--run-id", "aaaaaaaaaaab"], "not in this store: aaaaaaaaaaab"),
                        (["liverun", "--run-id", "aaaaaaaaaaab", "--run-id", "r3"], "not in this store: aaaaaaaaaaab"),
                        (["liverun", "--run-id", "r4"], "not finished: r4 (queued)"),
                        (["labels", str(sheet), "--run-id", "r4", "--run-id", "zzz"], "not in this store: zzz; not finished: r4")):
        with pytest.raises(SystemExit) as refused:
            evalkit_main([*argv, "--data-dir", str(tmp_path)])
        out, err = capsys.readouterr()
        assert refused.value.code == 2 and out == "" and named in err and "Traceback" not in err, (argv, err)
    assert not sheet.exists()
    with pytest.raises(liverun.UnknownRuns, match="aaaaaaaaaaab"):
        liverun.label_rows(store, ["r1", "aaaaaaaaaaab"])
    with pytest.raises(liverun.UnknownRuns, match=r"r4 \(queued\)"):
        liverun.report(store, ["r4"])
    assert liverun.report(store, ["r1", "r2"])["runs"] == 2                   # ids that are there and finished: as before
    assert evalkit_main(["liverun", "--data-dir", str(tmp_path), "--run-id", "r3"]) == 0
    assert json.loads(capsys.readouterr().out)["runs"] == 1


class _Parsed(dict):
    """A run as ``Store.get_run`` parses it, that a weak reference can watch."""
    __slots__ = ("__weakref__",)


def test_the_report_holds_one_parsed_run_at_a_time_and_keeps_only_its_numbers(tmp_path, monkeypatch):
    """`report` kept every parsed result: 50,001 runs took 2.5 GB. It reads one run at a time now; when the next run is
    read, at most the one before it is still alive (the loop's own variable), and none once the report is made."""
    import weakref
    store = _store(tmp_path, [(f"run{i:02d}", "done", _result(0.1, 10, 1, 2)) for i in range(30)])
    real, alive, most = store.get_run, [], 0

    def get_run(run_id):
        nonlocal most
        run = real(run_id)
        if run is None:
            return None
        alive[:] = [ref for ref in alive if ref() is not None]
        most = max(most, len(alive))
        parsed = _Parsed(run)
        alive.append(weakref.ref(parsed))
        return parsed

    monkeypatch.setattr(store, "get_run", get_run)
    r = liverun.report(store)
    assert r["runs"] == 30 and r["total_cost_eur"] == 3.0 and r["delivered_leads"]["n"] == 30
    assert most <= 1, f"{most} parsed runs were held at once"
    assert not [ref for ref in alive if ref() is not None], "the report kept a parsed run"


def test_a_gate_is_not_decided_on_fewer_than_fifty_judged_rows(tmp_path, capsys):
    """10 of 10 has a Wilson lower bound of 0.72, and met the 0.70 gate although the plan sizes the audit at about 100 leads.
    Below MIN_LABELLED judged rows a dial reads not met, says why and how many more rows it needs; at 50 the bound decides."""
    from phiuto.evalkit.stats import wilson
    assert liverun.MIN_LABELLED == 50 and wilson(10, 10)[0] > liverun.GATES["company_fit"]
    ten = _score_pair(tmp_path / "ten", ["y"] * 10, ["y"] * 10, capsys)
    assert (ten["gate_met"], ten["reason"], ten["rows_needed"]) == (False, "n below 50", 40)
    rows = [{"kind": "lead", "run_id": "r1", "lead_id": f"L{i}", "domain": f"c{i}.example", "company_fit": "y",
             "person_correct": "y"} for i in range(49)]
    one = liverun.score([rows])["dials"]
    for dial in ("company_fit", "person_correct"):                        # per dial, one labeller too
        assert (one[dial]["gate_met"], one[dial]["rows_needed"]) == (False, 1), dial
    disputed = _score_pair(tmp_path / "disputed", ["y"] * 50, ["y"] * 48 + ["n"] * 2, capsys)
    assert "reason" not in disputed, "a disputed row is a judged row: it counts toward the 50, and against the bound"
    fifty = _score_pair(tmp_path / "fifty", ["y"] * 50, ["y"] * 50, capsys)
    assert fifty["gate_met"] is True and "reason" not in fifty and "rows_needed" not in fifty


def test_the_rejected_sample_is_the_same_for_every_labeller_whatever_order_the_engine_listed_them(tmp_path):
    """The sample is hash-ordered so two people asked for the same sheet audit the same companies, and the engine's own
    list order cannot choose what is audited: the same rejected set listed backwards gives the same sample."""
    forward = _result(1.0, 60, 1, 10)
    backward = {**forward, "rejected": list(reversed(forward["rejected"]))}
    samples = [[row["domain"] for row in liverun.label_rows(_store(tmp_path / name, [("r1", "done", result)]), rejected=4)
                if row["kind"] == "rejected"] for name, result in (("a", forward), ("b", backward))]
    assert samples[0] == samples[1] and len(samples[0]) == 4
    assert samples[0] != [f"g{i}.example" for i in range(4)], "not simply the first four the engine listed"


NO_SUCH_USER = "~phiuto-no-such-user-9"


def test_a_path_under_a_user_this_machine_does_not_have_is_a_usage_error_not_a_traceback(store, tmp_path, monkeypatch,
                                                                                       capsys):
    """``Path.expanduser`` raises RuntimeError for ``~name/`` with no user ``name``: `score` raised it, and a PHIUTO_DATA_DIR
    spelled that way raised out of every command reading the store. --data-dir now takes ``~`` as the sheets did."""
    for argv in (["score", f"{NO_SUCH_USER}/sheet.csv"], ["liverun", "--data-dir", f"{NO_SUCH_USER}/data"],
                 ["labels", f"{NO_SUCH_USER}/sheet.csv", "--data-dir", str(tmp_path)]):
        with pytest.raises(SystemExit) as refused:
            evalkit_main(argv)
        err = capsys.readouterr().err
        assert refused.value.code == 2 and "a user name this machine does not have" in err and "Traceback" not in err, err
    monkeypatch.setenv("PHIUTO_DATA_DIR", f"{NO_SUCH_USER}/data")
    with pytest.raises(SystemExit) as refused:
        evalkit_main(["liverun"])
    err = capsys.readouterr().err
    assert refused.value.code == 2 and "PHIUTO_DATA_DIR" in err and "(RuntimeError)" in err and "Traceback" not in err
    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert evalkit_main(["liverun", "--data-dir", "~"]) == 0                     # the store under this user's ~
    assert json.loads(capsys.readouterr().out)["runs"] == 3


def test_a_dial_nobody_has_judged_yet_says_the_gate_is_not_met_instead_of_saying_nothing(tmp_path, capsys):
    """The runbook promises `gate_met: false` and `rows_needed` below 50 judged rows. A blank sheet (n = 0) and a sheet
    whose every row the two labellers disputed carried neither key, so a reader of the JSON found no verdict at all."""
    blank = liverun.score([[{"kind": "lead", "run_id": "r", "lead_id": str(i), "domain": f"d{i}.example"} for i in range(5)]])["dials"]
    for dial in ("company_fit", "person_correct"):
        assert (blank[dial]["gate_met"], blank[dial]["rows_needed"], blank[dial]["reason"]) == (False, 50, "n below 50"), dial
    disputed = _score_pair(tmp_path / "disputed", ["y"] * 5, ["n"] * 5, capsys)
    assert (disputed["n"], disputed["disputed"], disputed["gate_met"], disputed["rows_needed"]) == (0, 5, False, 45)
    assert "rate" not in disputed                                                    # no precision is invented for it


def test_a_sheet_that_failed_half_way_is_removed_so_the_retry_is_not_refused(store, tmp_path, monkeypatch):
    """The sheet is created O_EXCL and never overwritten. A write that died half-way (a full disk) left the half file, and the
    command that refuses to overwrite a sheet then refused every retry for a file nobody had labelled."""
    real = os.fdopen

    class Failing:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()

        def write(self, text):
            self.handle.write(text[:20])
            raise OSError(28, "No space left on device")

    monkeypatch.setattr(liverun.os, "fdopen", lambda fd, *a, **k: Failing(real(fd, *a, **k)))
    target = tmp_path / "sheet.csv"
    with pytest.raises(OSError):
        liverun.write_sheet(liverun.label_rows(store), target)
    assert not target.exists()
    monkeypatch.undo()
    assert liverun.write_sheet(liverun.label_rows(store), target) > 0                # the retry is not refused
    with pytest.raises(FileExistsError):                                              # and a finished sheet still is never overwritten
        liverun.write_sheet(liverun.label_rows(store), target)


@pytest.mark.parametrize("k, n", [(5, 3), (1, 0), (-1, 4)])
def test_an_interval_asked_for_impossible_counts_is_a_usage_error_not_a_traceback(k, n, capsys):
    with pytest.raises(SystemExit) as stopped:
        evalkit_main(["interval", str(k), str(n)])
    assert stopped.value.code == 2 and "Traceback" not in capsys.readouterr().err
