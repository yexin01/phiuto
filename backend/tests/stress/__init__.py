"""Stress, fuzz and resilience tests of the W1 backend (plan X2): seeded, bounded, deterministic, offline.

``fuzz.py`` is the harness (the seed and scale knobs, the generators, the CPU-ratio and memory helpers). Each
``test_stress_*.py`` file holds the properties of one module group; ``test_offline.py`` runs the W1 suites again in a
nested pytest with ``offline_plugin.py`` loaded, which turns any socket, process or secret-shaped environment read into
a failure. Default scale runs at every lane gate; ``PHIUTO_STRESS_SCALE=20`` is the deep run.

To extend: a new property goes in the file of its module group, draws its inputs from one ``Fuzz`` stream named after
the test, reports a failure with ``Fuzz.fail``, and gets a mutation row in plan X2 (ST-10).
"""
