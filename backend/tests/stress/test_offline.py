"""The offline proof (SEC-06, TEST-03, PY-04): the W1 suites run again in a NESTED pytest with ``offline_plugin.py``
loaded, and that run must end with no blocked event (socket connect, bind, send or name lookup, process start,
multiprocessing spawn, ``ctypes`` load, ``urllib``, ``http.client``) and no secret-shaped environment read through
``os.environ``, ``os.environb`` or ``posix.environ``. Negative controls (TEST-06) prove the plugin can fail: a socket
connect a test swallows still fails the run, a process is stopped before it starts, and every escape route a review
found (a multiprocessing spawn, a ``ctypes`` load, a bind, a reverse lookup, the two byte-keyed environments, the
wider secret-name pattern and its one allowed name) is recorded against the test that took it. What the plugin does
NOT see is listed in its docstring; this proof claims no more.

The plugin lives only in the child, so a peer's normal ``pytest`` run is untouched. The child gets a minimal
environment built here: ``PATH``, the stress knobs at scale 1, the recursion guard, and a private ``TMPDIR`` and
``HOME``; nothing else of the developer's shell, so no secret is even present in it. The nested run never runs this
file (``--ignore`` and the guard variable). It starts subprocesses, so it is a stress test, not a unit test (TEST-01).

OPT-IN: the nested run takes about 31 s, which a peer's normal ``pytest`` must not pay, so every test here is skipped
unless ``PHIUTO_OFFLINE_PROOF=1`` (lane gates and the deep run set it):
``cd backend && PHIUTO_OFFLINE_PROOF=1 uv run pytest tests/stress/test_offline.py -o addopts="" -p no:warnings -q``.
The child never inherits that variable (its environment is built from scratch), so the nested run cannot recurse.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.stress.fuzz import stress_seed

BACKEND = Path(__file__).resolve().parents[2]
NESTED = "PHIUTO_OFFLINE_NESTED"
TIMEOUT_S = 600                   # [S] the nested W1 run took about 25 s on 2026-10-07; this only stops a hang
GUARD = "the nested offline run does not run itself (recursion guard)"
PROOF = "PHIUTO_OFFLINE_PROOF"

# Every test in this file launches a nested run; there is no cheap unit test of the plugin to leave unmarked.
pytestmark = pytest.mark.skipif(os.environ.get(PROOF) != "1",
                                reason="the offline proof runs ~31 s: set PHIUTO_OFFLINE_PROOF=1 (lane gates and the deep run do)")


def _nested(paths: list[str], tmp_path: Path) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    report = tmp_path / "offline-report.json"
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1",
           "PHIUTO_STRESS_SCALE": "1", "PHIUTO_STRESS_SEED": str(stress_seed()), NESTED: "1",
           "PHIUTO_OFFLINE_REPORT": str(report), "TMPDIR": str(tmp_path), "HOME": str(tmp_path)}
    command = [sys.executable, "-B", "-m", "pytest", *paths, "--ignore=tests/stress/test_offline.py", "-p", "tests.stress.offline_plugin",
               "-p", "no:cacheprovider", "-o", "addopts=", "-p", "no:warnings", "-q"]
    done = subprocess.run(command, cwd=BACKEND, env=env, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    return done, json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}


def _w1_suites() -> list[str]:
    knowledge = sorted(p.relative_to(BACKEND).as_posix() for p in BACKEND.glob("tests/test_knowledge_*.py"))
    agent = sorted(p.relative_to(BACKEND).as_posix() for p in BACKEND.glob("tests/test_agent_*.py"))
    assert knowledge and agent, "the W1 suites are not in this tree: run plan X2 after K0a, BE0 and K0"
    return [*knowledge, *agent, "tests/stress"]


def test_the_w1_suites_run_with_no_socket_no_process_and_no_secret_read(tmp_path: Path) -> None:
    """Seen red 2026-10-09 (scratch copy) (mutant: the report is never written; red at ``assert report``)."""
    if os.environ.get(NESTED) == "1":
        pytest.skip(GUARD)
    suites = _w1_suites()
    done, report = _nested(suites, tmp_path)
    tail = (done.stdout + done.stderr)[-3_000:]
    assert report, tail                                                     # the plugin ran and wrote its report
    assert report["violations"] == [] and report["env_reads"] == [], (report["violations"][:5], report["env_reads"][:5])
    assert done.returncode == 0, tail
    assert report["tests"] >= 1_000, report["tests"]                        # the W1 suites ran, not an empty collection


SWALLOWED = '''
import os
import socket


def test_a_clean_test_passes():
    assert sum([1, 2]) == 3


def test_a_socket_connect_that_the_test_swallows():
    probe = socket.socket(socket.AF_UNIX)
    try:
        probe.connect("x2-offline-probe.sock")       # a relative path that does not exist: nothing listens, nothing is sent
    except Exception:
        pass
    finally:
        probe.close()


def test_a_secret_shaped_environment_read():
    assert os.environ.get("PHIUTO_X2_PROBE_" + "TOKEN") is None
'''

PROCESS = '''
import subprocess
import sys


def test_a_process_start():
    subprocess.Popen([sys.executable, "-c", "pass"]).wait()
'''

# The escape routes the X2 lane review found (each one swallowed, so only the plugin's record can fail the run). The
# bind and the reverse lookup are stopped before they run: nothing listens and nothing is looked up.
ESCAPES = '''
import os
import socket


def test_a_spawned_process():
    import multiprocessing
    try:
        child = multiprocessing.get_context("spawn").Process(target=os.getpid)
        child.start()
        child.join()
    except Exception:
        pass


def test_a_ctypes_load():
    try:
        import ctypes
        ctypes.CDLL(None)
    except Exception:
        pass


def test_a_bind():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", 0))
    except Exception:
        pass
    finally:
        probe.close()


def test_a_reverse_lookup():
    try:
        socket.getnameinfo(("127.0.0.1", 80), 0)
    except Exception:
        pass


def test_an_environb_read():
    assert os.environb.get(b"PHIUTO_X2_PROBE_" + b"SECRET") is None


def test_a_posix_environ_read():
    import posix
    assert posix.environ.get(b"PHIUTO_X2_PROBE_" + b"TOKEN") is None


def test_the_secret_name_pattern():
    # each secret-shaped name below matches exactly one alternative of the pattern, so dropping any one is seen
    for name in ("PHIUTO_PROMPT_CACHE_" + "KEY", "PHIUTO_X2_DB" + "_PASS", "PHIUTO_X2_DB" + "PASSWD", "PHIUTO_X2_" + "CREDENTIALS",
                 "PHIUTO_X2_SENTRY_" + "DSN", "PATH", "HOME", "PHIUTO_STRESS_SEED"):
        os.environ.get(name)
'''


def _by_test(rows: list[dict[str, str]], field: str) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for row in rows:
        grouped.setdefault(row["test"].rsplit("::", 1)[-1], []).append(row[field])
    return grouped


def test_a_violation_the_test_swallowed_still_fails_the_run(tmp_path: Path) -> None:
    """A connect the test swallows and a secret-shaped read both reach the report and fail the session.

    Seen red 2026-10-09 (scratch copy) (mutant: ``"socket.connect"`` removed from ``BLOCKED_EVENTS`` in the plugin).
    Seen red 2026-10-09 (scratch copy) (mutant: ``TOKEN`` removed from ``SECRET_NAME``).
    Seen red 2026-10-09 (scratch copy) (mutant: the report is never written, ``if target and False:``).
    Seen red 2026-10-09 (scratch copy) (mutant: a recorded violation no longer sets the session's exit status).
    Seen red 2026-10-09 (scratch copy) (mutant: ``watches`` ignores the paths the run was given).
    """
    if os.environ.get(NESTED) == "1":
        pytest.skip(GUARD)
    probe = tmp_path / "test_offline_probe.py"
    probe.write_text(SWALLOWED, encoding="utf-8")
    done, report = _nested([str(probe)], tmp_path)
    assert "3 passed" in done.stdout and done.returncode == 1, done.stdout[-2_000:]
    assert [v["event"] for v in report["violations"]] == ["socket.connect"]
    assert [r["name"] for r in report["env_reads"]] == ["PHIUTO_X2_PROBE_" + "TOKEN"]


def test_a_process_is_stopped_before_it_starts(tmp_path: Path) -> None:
    """Seen red 2026-10-09 (scratch copy) (mutant: ``"subprocess.Popen"`` removed from ``BLOCKED_EVENTS``).
    Seen red 2026-10-09 (scratch copy) (mutant: the arming gate inverted, so the child installs no hook)."""
    if os.environ.get(NESTED) == "1":
        pytest.skip(GUARD)
    probe = tmp_path / "test_offline_process.py"
    probe.write_text(PROCESS, encoding="utf-8")
    done, report = _nested([str(probe)], tmp_path)
    assert "1 failed" in done.stdout and "OfflineViolation" in done.stdout, done.stdout[-2_000:]
    assert [v["event"] for v in report["violations"]] == ["subprocess.Popen"]


def test_every_escape_route_the_review_found_is_recorded(tmp_path: Path) -> None:
    """A multiprocessing spawn, a ctypes load, a bind, a reverse lookup, a read through ``os.environb`` and through
    ``posix.environ``, and the wider secret-name pattern are each recorded against their own test; the one allowed name
    (``PHIUTO_PROMPT_CACHE_KEY``) and plain names are not.

    Seen red 2026-10-09 (scratch copy), one mutant each in the plugin: ``socket.bind``, ``socket.getnameinfo``,
    ``ctypes.dlopen`` or ``FORK_EXEC`` removed from ``BLOCKED_EVENTS``; the fork_exec wrapper not installed;
    ``os.environb`` left on its own dict; ``posix.environ`` not replaced; bytes names not decoded; the allow-list
    ignored; ``_PASS``, ``PASSWD``, ``CREDENTIALS`` or ``DSN`` dropped from ``SECRET_NAME``; the dict's ``get`` unwatched.
    """
    if os.environ.get(NESTED) == "1":
        pytest.skip(GUARD)
    probe = tmp_path / "test_offline_escapes.py"
    probe.write_text(ESCAPES, encoding="utf-8")
    done, report = _nested([str(probe)], tmp_path)
    assert "7 passed" in done.stdout and done.returncode == 1, done.stdout[-2_000:]
    assert _by_test(report["violations"], "event") == {
        "test_a_spawned_process": ["_posixsubprocess.fork_exec"], "test_a_ctypes_load": ["ctypes.dlopen"],
        "test_a_bind": ["socket.bind"], "test_a_reverse_lookup": ["socket.getnameinfo"]}
    assert _by_test(report["env_reads"], "name") == {
        "test_an_environb_read": ["PHIUTO_X2_PROBE_" + "SECRET"], "test_a_posix_environ_read": ["PHIUTO_X2_PROBE_" + "TOKEN"],
        "test_the_secret_name_pattern": ["PHIUTO_X2_DB" + "_PASS", "PHIUTO_X2_DB" + "PASSWD", "PHIUTO_X2_" + "CREDENTIALS",
                                         "PHIUTO_X2_SENTRY_" + "DSN"]}
