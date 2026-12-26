"""V2 — calibration measurement (docs/PIPELINE-STEP-5-6-7 §4 V2)."""
import json
import random
import time

import pytest

from phiuto.calibration import INDICATIVE, brier, ece, isotonic_fit, platt_fit, reliability, report
from phiuto.evalkit.dbread import ReadOnlyStore


def _sample(rng, n, honest=True):
    out = []
    for _ in range(n):
        s = rng.random()
        out.append((s, rng.random() < (s if honest else 0.5)))
    return out


def test_honest_scores_are_calibrated_and_independent_labels_are_not():
    rng = random.Random(1)
    assert ece(_sample(rng, 5000)) < 0.05
    assert ece(_sample(rng, 5000, honest=False)) > 0.1


def test_a_perfect_predictor_has_brier_zero_and_empty_input_has_none():
    assert brier([(1.0, True), (0.0, False)]) == 0.0
    assert brier([]) is None and ece([]) is None and reliability([]) == []


def test_scores_outside_the_unit_range_are_clamped_and_non_numbers_dropped():
    pairs = [(1.7, True), (-3, False), (float("nan"), True), ("x", True), (float("inf"), True)]
    assert brier(pairs) == 0.0
    assert [b.n for b in reliability(pairs)] == [1, 1]


def test_isotonic_output_is_monotone():
    for seed in range(20):
        knots = isotonic_fit(_sample(random.Random(seed), 300, honest=seed % 2 == 0))
        ys = [y for _, y in knots]
        assert ys == sorted(ys) and all(0 <= y <= 1 for y in ys)


def test_platt_does_not_diverge_on_separable_data_and_is_none_for_one_label():
    fit = platt_fit([(0.1, False)] * 50 + [(0.9, True)] * 50)
    assert fit is not None and fit[0] > 0 and all(abs(v) < 1e4 for v in fit)
    assert platt_fit([(0.5, True)] * 10) is None and platt_fit([]) is None


def test_the_report_says_when_there_are_too_few_outcomes():
    r = report([(0.5, True)] * 3, "company_fit")
    assert not r.enough and "not enough" in r.note and r.platt is None
    assert report([], "company_fit").n == 0


def test_a_fit_is_printed_only_from_two_hundred():
    rng = random.Random(3)
    assert report(_sample(rng, INDICATIVE + 5), "d").platt is None
    full = report(_sample(rng, 400), "d")
    assert full.enough and full.platt is not None and full.isotonic


def test_a_hundred_thousand_pairs_in_two_seconds():
    data = _sample(random.Random(5), 100_000)
    t = time.perf_counter()
    reliability(data), brier(data), ece(data)
    assert time.perf_counter() - t < 2


# ── what is read from a workspace ──


def _lead(i, fit, person):
    return {"id": f"l{i}", "confidence": {"company_fit": fit, "person_identification": person}}


def test_the_reader_joins_marks_to_scores_and_survives_malformed_runs(settings, store):
    for run_id, result in (("a", json.dumps({"leads": [_lead(i, 0.8, 0.6) for i in range(50)]})),
                           ("bad", "{not json"), ("scalar", json.dumps({"leads": 7})), ("list", json.dumps([1, 2])),
                           ("mixed", json.dumps({"leads": [1, None, "x", _lead(0, "high", None), _lead(1, 0.2, 0.2)]}))):
        store.create_run(run_id, "https://x.example", {})
        store.update_run(run_id, result_json=result)
    store.create_run("none", "https://x.example", {})       # no result at all
    for run_id, lead, mark in (("a", "l0", "meeting"), ("a", "l1", "bad_fit"), ("a", "l2", "wrong_person"),
                               ("a", "l3", "lost"), ("a", "l4", "contact"), ("bad", "l0", "won"),
                               ("scalar", "l0", "won"), ("list", "l0", "won"), ("none", "l0", "won"),
                               ("mixed", "l0", "won"), ("mixed", "l1", "bad_fit"), ("ghost", "l0", "won")):
        store.set_outcome(run_id, lead, mark)
    reader = ReadOnlyStore(settings.db_path)
    assert sorted(reader.calibration_pairs("company_fit")) == [(0.2, False), (0.8, False), (0.8, True)]
    assert sorted(reader.calibration_pairs("person_identification")) == [(0.6, False), (0.6, True)]
    with pytest.raises(ValueError):
        reader.calibration_pairs("timing")
    assert len(reader.calibration_pairs("company_fit", limit=1)) == 1
    reader.close()


def test_the_reader_is_fast_on_a_thousand_runs(settings, store):
    for r in range(1000):
        store.create_run(f"r{r}", "https://x.example", {})
        store.update_run(f"r{r}", result_json=json.dumps({"leads": [_lead(i, 0.5, 0.5) for i in range(50)]}))
        store.set_outcome(f"r{r}", "l1", "meeting")
    reader = ReadOnlyStore(settings.db_path)
    t = time.perf_counter()
    assert len(reader.calibration_pairs("company_fit")) == 1000
    assert time.perf_counter() - t < 3
    reader.close()


def test_the_cli_prints_the_report_for_a_store(tmp_path, capsys, monkeypatch):
    from phiuto.evalkit.__main__ import main
    from phiuto.store import Store
    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    from phiuto.config import get_settings
    Store(get_settings().db_path)
    assert main(["calibration", "--data-dir", str(tmp_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["company_fit"]["n"] == 0 and "not enough" in out["company_fit"]["note"]


def test_nothing_at_runtime_imports_calibration():
    """Calibration reads outcomes and may only ever be read by a person: the offline evaluation kit imports it, and
    no module the engine or the server runs imports either of them (so neither reaches the runtime through the other).
    One thing of the kit is read at runtime: ``versions``, the stamp a mark is kept with (``marks.version_stamp``). It
    reads no outcome, and it imports nothing else of the kit."""
    import ast
    import pathlib
    root = pathlib.Path(__file__).parent.parent / "phiuto"

    def imported(path, *, stamp_allowed: bool = True):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                module, names = (node.module or "").split("."), [alias.name for alias in node.names]
                if stamp_allowed and module == ["evalkit"] and names == ["versions"]:
                    continue
                yield from module
                yield from names
            elif isinstance(node, ast.Import):
                yield from (part for alias in node.names for part in alias.name.split("."))

    runtime = [p for p in root.rglob("*.py")
               if p.relative_to(root).parts[0] != "evalkit" and p.name != "calibration.py"]
    offenders = [str(p.relative_to(root)) for p in runtime if {"calibration", "evalkit"} & set(imported(p))]
    assert offenders == []
    # the stamp is no way round: it reaches neither calibration nor another module of the kit
    kit = {p.stem for p in (root / "evalkit").glob("*.py")} | {"calibration", "evalkit"}
    assert not kit & set(imported(root / "evalkit" / "versions.py", stamp_allowed=False))
