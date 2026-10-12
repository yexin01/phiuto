"""The register-sync sidecar keeps Sweden's annual-report directory as a second, independent step (``deploy/register-sync.py``;
``phiuto/filings_se.py``). The loop is driven one pass at a time with the child process replaced, so nothing is run, nothing
sleeps and nothing touches the network."""

from __future__ import annotations

import importlib.util
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from phiuto import filings_se, registers_se
from phiuto.filings_se import FilingsIndex

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"


def sidecar():
    spec = importlib.util.spec_from_file_location("phiuto_register_sync_filings", DEPLOY / "register-sync.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def loop(tmp_path, monkeypatch):
    """(module, calls): the sidecar pointed at ``tmp_path``, ``sync_once`` recording which module it was asked to run (and
    answering from ``module.answers``), and the loop ending after its first pass."""
    for name in ("PHIUTO_OFFLINE", "PHIUTO_REGISTERS", "PHIUTO_FILINGS_SE", "PHIUTO_REGISTER_SYNC_DAYS", "PHIUTO_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PHIUTO_REGISTER_DIR", str(tmp_path))
    module = sidecar()
    calls: list[str] = []
    module.answers = {module.REGISTER_MODULE: 0, module.FILINGS_MODULE: 0}

    def fake_sync_once(directory, name=module.REGISTER_MODULE):
        calls.append(name)
        if name == module.REGISTER_MODULE and module.answers[name] == 0:
            (directory / module.INDEX_NAME).write_bytes(b"x")
        if name == module.FILINGS_MODULE and module.answers[name] == 0:
            FilingsIndex(directory).touch()
        return module.answers[name]

    monkeypatch.setattr(module, "sync_once", fake_sync_once)
    monkeypatch.setattr(module.stop, "wait", lambda _t=None: module.stop.set())      # one pass, then stop
    yield module, calls
    module.stop.clear()


def test_the_names_the_sidecar_repeats_are_the_names_the_app_uses():
    module = sidecar()
    assert module.FILINGS_NAME == filings_se.DB_NAME and module.INDEX_NAME == registers_se.DB_NAME
    assert importlib.util.find_spec(module.FILINGS_MODULE) and importlib.util.find_spec(module.REGISTER_MODULE)


def test_a_first_start_builds_the_register_and_then_the_annual_report_directory(loop):
    module, calls = loop
    assert module.loop() == 0
    assert calls == [module.REGISTER_MODULE, module.FILINGS_MODULE]


def test_a_directory_synced_today_is_not_synced_again(loop, tmp_path):
    module, calls = loop
    (tmp_path / module.INDEX_NAME).write_bytes(b"x")
    FilingsIndex(tmp_path).touch()
    assert module.loop() == 0 and calls == []


def test_a_directory_a_week_old_is_synced_again(loop, tmp_path):
    module, calls = loop
    (tmp_path / module.INDEX_NAME).write_bytes(b"x")
    FilingsIndex(tmp_path).touch()
    with sqlite3.connect(tmp_path / module.FILINGS_NAME) as con:
        con.execute("UPDATE meta SET value=? WHERE key='synced_at'", ((date.today() - timedelta(days=8)).isoformat(),))
    assert module.loop() == 0 and calls == [module.FILINGS_MODULE]


def test_a_failed_annual_report_sync_does_not_touch_the_registers(loop, capsys):
    module, calls = loop
    module.answers[module.FILINGS_MODULE] = 1
    assert module.loop() == 0
    assert calls == [module.REGISTER_MODULE, module.FILINGS_MODULE]
    out = capsys.readouterr().out
    assert "annual-report sync exited 1" in out and "Next attempt in 1 h" in out
    assert "the sync exited" not in out                                  # the register's own failure message never fired


def test_a_failed_register_sync_does_not_stop_the_annual_report_step(loop):
    module, calls = loop
    module.answers[module.REGISTER_MODULE] = 1
    assert module.loop() == 0
    assert calls == [module.REGISTER_MODULE, module.FILINGS_MODULE]


def test_the_annual_report_step_can_be_switched_off(loop, monkeypatch, capsys):
    module, calls = loop
    monkeypatch.setenv("PHIUTO_FILINGS_SE", "0")
    assert module.loop() == 0 and calls == [module.REGISTER_MODULE]
    assert "PHIUTO_FILINGS_SE=0" in capsys.readouterr().out


@pytest.mark.parametrize("name,value", [("PHIUTO_REGISTERS", "0"), ("PHIUTO_OFFLINE", "1")])
def test_a_deployment_with_no_registers_or_no_network_syncs_neither(loop, monkeypatch, name, value):
    module, calls = loop
    monkeypatch.setenv(name, value)
    assert module.loop() == 0 and calls == []


def test_the_age_is_what_the_index_says_it_is(tmp_path):
    module = sidecar()
    assert module.filings_age_days(tmp_path) is None                                   # no file
    (tmp_path / module.FILINGS_NAME).write_bytes(b"not sqlite")
    assert module.filings_age_days(tmp_path) is None                                   # not a database
    (tmp_path / module.FILINGS_NAME).unlink()
    FilingsIndex(tmp_path).touch()
    assert module.filings_age_days(tmp_path) == 0.0
    with sqlite3.connect(tmp_path / module.FILINGS_NAME) as con:
        con.execute("UPDATE meta SET value=? WHERE key='synced_at'", ((date.today() - timedelta(days=10)).isoformat(),))
    assert module.filings_age_days(tmp_path) == 10.0


def test_the_hand_command_syncs_the_annual_report_directory(loop, monkeypatch):
    module, calls = loop
    monkeypatch.setattr(module.signal, "signal", lambda *_a: None)                     # main() installs handlers; not in a test run
    assert module.main(["--once-filings"]) == 0 and calls == [module.FILINGS_MODULE]
    calls.clear()
    assert module.main(["--once"]) == 0 and calls == [module.REGISTER_MODULE]
