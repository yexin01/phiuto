"""Same input, same output, under any hash seed (PY-13, master principle 6): ``hashseed_probe.py`` runs in three fresh
interpreters with ``PYTHONHASHSEED`` 0, 1 and 12345 and must print the same bytes.

This test starts subprocesses, so it lives in the stress suite and not in a unit file (TEST-01). The child gets a
minimal environment built here (no inherited variable but ``PATH``), so nothing of the developer's shell reaches it.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
SEEDS = ("0", "1", "12345")
TIMEOUT_S = 120                  # [S] one probe takes about a second; this only stops a hang


def _probe(seed: str) -> str:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONHASHSEED": seed, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
    done = subprocess.run([sys.executable, "-B", "-m", "tests.stress.hashseed_probe"], cwd=BACKEND, env=env, capture_output=True,
                          text=True, timeout=TIMEOUT_S, check=False)
    assert done.returncode == 0, done.stderr[-2_000:]
    return done.stdout


def test_the_w1_outputs_do_not_depend_on_the_hash_seed() -> None:
    """Seen red 2026-10-09 (scratch copy) (mutant: ``Index.search`` weighs ``list(set(...))`` of the query terms instead of the sorted list)."""
    if os.environ.get("PHIUTO_OFFLINE_NESTED") == "1":
        pytest.skip("starts subprocesses, which the nested offline run forbids; the outer stress run covers it")
    outputs = {seed: _probe(seed) for seed in SEEDS}
    first = json.loads(outputs[SEEDS[0]])
    assert first["searches"] and first["static"] and first["resolved"]["answer"]["blocks"]       # the probe measured something
    assert len(set(outputs.values())) == 1, {seed: len(out) for seed, out in outputs.items()}
