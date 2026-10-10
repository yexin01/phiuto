"""A pytest plugin for the NESTED run of ``test_offline.py`` only: it makes "W1 calls no model and no network" a check.

Loaded with ``-p tests.stress.offline_plugin`` in a child process; a peer's normal ``pytest`` never loads it (it is not a
``conftest.py`` and no file imports it), and ``sys.addaudithook`` cannot be removed, which is why it lives only in the
child. Importing it does nothing; :func:`pytest_configure` arms it only when ``PHIUTO_OFFLINE_REPORT`` is set (the child
environment ``test_offline.py`` builds), so even a stray ``-p`` without that variable installs no hook. Armed, it installs:

* an audit hook that RAISES :class:`OfflineViolation` on every event of :data:`BLOCKED_EVENTS` before the operation
  runs: a socket connect, bind, send or name lookup (forward and reverse, ``getnameinfo`` too), a process start
  (``subprocess``, ``os.system``, ``posix_spawn``, ``fork``, ``exec``), a ``ctypes`` library load (the way round the
  socket events through libc), an ``urllib`` request, an ``http.client``, ``ftplib`` or ``smtplib`` connect, a browser;
* a wrapper around ``_posixsubprocess.fork_exec`` that raises the same way, because multiprocessing's ``spawn`` and
  ``forkserver`` start a process through it with no audit event;
* a watch on the one dict behind ``os.environ``, ``os.environb`` and ``posix.environ`` that RECORDS (never raises) a
  read of a variable whose name matches :data:`SECRET_NAME` (and is not in :data:`SECRET_ALLOW`), made while a frame of
  a watched file is on the stack: the paths the run was given plus ``phiuto/agent`` and ``phiuto/knowledge``. Only the
  name is recorded, never a value.

NOT detected (the claim is no wider than this): a pure-Python file write outside the temporary directory, ``os.kill``,
``socket.socketpair``, the bare creation of a socket object (``socket.__new__`` fires in the clean W1 suites, so it
is allowed), and anything a compiled extension does in C without an audit event (a ``getenv``, a socket).

Every violation is recorded with the test that caused it, so one a test swallowed (``except Exception: pass``) still
fails the session. At the end it writes ``{"violations", "env_reads", "tests"}`` as JSON to ``PHIUTO_OFFLINE_REPORT``
and prints one summary line.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from types import FrameType
from typing import Any

import pytest

FORK_EXEC = "_posixsubprocess.fork_exec"      # not an audit event: the name the fork_exec wrapper reports under
BLOCKED_EVENTS = frozenset({
    "socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg",
    "socket.bind", "socket.getnameinfo", "ctypes.dlopen",
    "subprocess.Popen", "os.system", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "urllib.Request",
    "http.client.connect", "ftplib.connect", "smtplib.connect", "webbrowser.open", FORK_EXEC,
})
BLOCKED_PREFIXES = ("os.exec",)
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|_PASS|PASSWD|CREDENTIALS|DSN", re.IGNORECASE)
SECRET_ALLOW = frozenset({"PHIUTO_PROMPT_CACHE_KEY"})    # a cache key's name, not a secret
W1_PACKAGES = ("phiuto/agent/", "phiuto/knowledge/")
FRAMES_MAX = 80                  # stack frames looked at per environment read
REPORT_VARIABLE = "PHIUTO_OFFLINE_REPORT"


class OfflineViolation(RuntimeError):
    """A W1 test or module tried to reach the network or start a process."""


class Recorder:
    """What the nested run did that W1 must never do."""

    def __init__(self, watched: tuple[str, ...]) -> None:
        self.watched = watched
        self.violations: list[dict[str, str]] = []
        self.env_reads: list[dict[str, str]] = []
        self.current = "(collection)"
        self.tests = 0

    def audit(self, event: str, args: tuple[Any, ...]) -> None:
        if event in BLOCKED_EVENTS or event.startswith(BLOCKED_PREFIXES):
            self.violations.append({"event": event, "test": self.current})
            raise OfflineViolation(f"offline run: {event} is not allowed in W1 ({self.current})")

    def watches(self, frame: FrameType | None) -> bool:
        for _ in range(FRAMES_MAX):
            if frame is None:
                return False
            name = frame.f_code.co_filename.replace(os.sep, "/")
            if name.startswith(self.watched) or any(package in name for package in W1_PACKAGES):
                return True
            frame = frame.f_back
        return False

    def env_read(self, name: object, frame: FrameType | None) -> None:
        if isinstance(name, bytes):
            name = os.fsdecode(name)
        if isinstance(name, str) and name not in SECRET_ALLOW and SECRET_NAME.search(name) and self.watches(frame):
            self.env_reads.append({"name": name, "test": self.current})


def _watch_environ(recorder: Recorder) -> None:
    """Replace the one dict that ``os.environ``, ``os.environb`` and ``posix.environ`` share with a copy whose class
    tells ``recorder`` about every item read. ``os.getenv``, ``environ.get``, ``in`` and ``[]`` on the two mappings end
    in its ``__getitem__``; ``get``, ``in`` and ``[]`` on ``posix.environ`` itself end in the three methods below. A
    single watch point, so one read is recorded once."""

    class WatchedData(dict):  # type: ignore[type-arg]
        def __getitem__(self, key: Any) -> Any:
            recorder.env_read(key, sys._getframe(1))
            return super().__getitem__(key)

        def get(self, key: Any, default: Any = None) -> Any:
            recorder.env_read(key, sys._getframe(1))
            return super().get(key, default)

        def __contains__(self, key: object) -> bool:
            recorder.env_read(key, sys._getframe(1))
            return super().__contains__(key)

    data = WatchedData(os.environ._data)  # type: ignore[attr-defined]
    for mapping in (os.environ, getattr(os, "environb", None)):
        if mapping is not None:
            mapping._data = data  # type: ignore[union-attr]
    posix = sys.modules.get("posix")
    if posix is not None:
        posix.environ = data  # type: ignore[attr-defined]


def _wrap_fork_exec(recorder: Recorder) -> None:
    """Report every ``_posixsubprocess.fork_exec`` call as :data:`FORK_EXEC` before it runs (multiprocessing's
    ``spawn`` and ``forkserver`` call it without an audit event; ``subprocess.Popen`` is stopped earlier, by its own)."""
    try:
        import _posixsubprocess
    except ImportError:          # not POSIX: there is no fork_exec to wrap
        return
    original = _posixsubprocess.fork_exec

    def fork_exec(*args: Any, **kwargs: Any) -> Any:
        recorder.audit(FORK_EXEC, args)
        return original(*args, **kwargs)

    _posixsubprocess.fork_exec = fork_exec


RECORDER = pytest.StashKey[Recorder]()


def pytest_configure(config: pytest.Config) -> None:
    if not os.environ.get(REPORT_VARIABLE, ""):
        return                   # not the child test_offline.py builds: an audit hook cannot be removed, so install none
    watched = tuple(str(Path(arg.split("::")[0]).resolve()).replace(os.sep, "/") for arg in config.args if not arg.startswith("-"))
    recorder = Recorder(watched)
    config.stash[RECORDER] = recorder
    sys.addaudithook(recorder.audit)
    _watch_environ(recorder)
    _wrap_fork_exec(recorder)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item: pytest.Item, nextitem: pytest.Item | None) -> None:
    recorder = item.config.stash.get(RECORDER, None)
    if recorder is not None:
        recorder.current = item.nodeid
        recorder.tests += 1


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    recorder = session.config.stash.get(RECORDER, None)
    if recorder is None:
        return
    if recorder.violations or recorder.env_reads:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
    target = os.environ.get(REPORT_VARIABLE, "")
    if target:
        Path(target).write_text(json.dumps({"violations": recorder.violations, "env_reads": recorder.env_reads,
                                            "tests": recorder.tests}), encoding="utf-8")


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: pytest.Config) -> None:
    recorder = config.stash.get(RECORDER, None)
    if recorder is None:
        return
    terminalreporter.write_line(f"offline: {len(recorder.violations)} blocked event(s), {len(recorder.env_reads)} secret-shaped "
                                f"environment read(s), {recorder.tests} test(s)")
    for item in recorder.violations + recorder.env_reads:
        terminalreporter.write_line(f"offline: {item}")
