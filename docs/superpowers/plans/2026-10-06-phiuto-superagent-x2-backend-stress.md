# Backend Stress, Fuzz, Resilience and the Offline Proof (X2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Read the [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) first: they bind every task here and win over the planning skill. Steps use checkbox (`- [ ]`) syntax for tracking. This plan has NO commit steps: git is read-only; each task ends with a Checkpoint, never a stage or a commit.

**Goal:** Build `backend/tests/stress/`, the seeded stress, fuzz and resilience suite of the W1 backend (the code of plans K0a, BE0 and K0), and the offline proof: the W1 suites re-run in a nested pytest where any socket, process or secret-shaped environment read fails the run. Nothing in `backend/phiuto/` is created or edited.

**Architecture:** One new test package. `fuzz.py` is the harness (two knobs, `PHIUTO_STRESS_SEED` and `PHIUTO_STRESS_SCALE`; a `Fuzz` class over `random.Random`; CPU-time ratio and `tracemalloc` helpers). Nine `test_stress_*.py` files hold the properties of one module group each (text, wire, output net and answer, knowledge core, front door, memory, concurrency, hash seed, and the harness itself). `offline_plugin.py` is a pytest plugin that only `test_offline.py`'s child process loads: an audit hook raises on network and process events and a watched `os.environ` records secret-shaped reads, so a peer's normal `pytest` never sees it. Five defects the properties found in the plans' code (section Findings) were fixed by their owners on 2026-10-07; each fix is now asserted by a plain test and guarded by a mutation row that reverts it.

**Tech Stack:** Python 3.13 standard library (`random`, `tracemalloc`, `threading`, `sys.addaudithook`, `subprocess` in the two stress files that must start a child), pytest (already pinned). No new dependency.

**Spec:** [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) section 6 (ST-01 to ST-07, ST-09, ST-10), PY-04, PY-06, PY-11 to PY-15, TEST-03, TEST-05, TEST-06, SEC-06 and its enforcement map row "Offline proof ... X2"; master spec `docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md` section 8 (W1 calls no model and no network); the review stress-gap tables of plans K0a, BE0 and K0 (used as a menu: every test here extends a plan's own tests and repeats none of them).

**Depends on / feeds:** runs AFTER K0a (`2026-10-06-phiuto-superagent-w1a-knowledge-core-k0a.md`), BE0 (`...-w1b-backend-pure-modules-be0.md`) and K0 (`...-w1c-knowledge-front-door-k0.md`): it imports their modules and their test helpers `tests/agent_tables.py` (`source`, `table`, `QUOTE`) and `tests/test_public_mode.public_config` (existing). Tested against the plan versions of 2026-10-07 named in "How this plan was checked". Feeds the lane gates (default scale) and the W1 exit gate (deep scale, `PHIUTO_STRESS_SCALE=20`), and hands five findings to the plan owners. If `backend/phiuto/knowledge/static.py`, `backend/phiuto/agent/answer.py` or `backend/tests/agent_tables.py` is missing, STOP (BLOCKED): a plan this one tests has not landed.

## Global Constraints

The index's [Global Constraints](2026-10-06-phiuto-superagent-implementation-index.md#global-constraints) bind every task; this list copies none of them and adds only what bites here.

- **Owned path:** `backend/tests/stress/` (pattern `^backend/tests/stress/`). Every file of this plan is NEW and lives there. No existing file and no file of another plan is edited, except for the seconds a mutation row lives (below).
- **Invisible and look-alike characters** are numbers (`chr(0x202E)`, a tuple of code points) or eight-digit escapes (`"\U00002028"`); never a raw character and never the four-digit backslash-u form: the harness builds every hostile string at run time. A Python source line that must show an escaped sequence spells the backslash through a variable (`bs = "\\"`), as Task 1's failure-message test does.
- **Hermetic and bounded (TEST-03, ST-02, ST-09):** every random draw comes from `Fuzz` (seeded); no wall clock (CPU time through `time.process_time_ns`, or a ratio); no network; files only under pytest's `tmp_path`; every iteration count is `scaled(n)` so `PHIUTO_STRESS_SCALE=20` is the deep run. Only `test_offline.py` and `test_stress_hashseed.py` start subprocesses (TEST-01 keeps those out of unit files); each child gets an environment built from scratch (`PATH`, the knobs, the guard), never a copy of the developer's.
- **Budgets (ST-04, ST-05):** ratios and structural bounds first: `LINEAR_RATIO_MAX = 8.0` for 4N over N, `CAP_RATIO_MAX = 1.5` when the part past a cap is never read; memory multiples and slacks are named `[S]` constants with about four times the measured value. No absolute CPU ceiling is added.
- **Defects found are not fixed here.** A property that the plans' code fails is a finding for the owner, pinned meanwhile by a test marked `xfail(strict=True)` that asserts the CORRECT behaviour; never weaken a property to make it pass. The five findings of the first check (X2-01 to X2-05) are fixed in K0a and BE0, so this plan carries no `xfail` marker: their tests assert the fixed behaviour, and mutations M19 to M24 revert each fix.
- **Mutation rows on another plan's module.** The modules under test were created by K0a, BE0 and K0 (program-owned files, not a peer's). Apply the mutant with ONE exact-string `Edit` to that module, run only the named test, see it RED for the stated reason, restore with the inverse `Edit` at once, run the test again and see it GREEN. A mutant lives for seconds and is never left in place, whatever happens (protocol section 10). If the anchor is absent or not unique, stop and report NEEDS_CONTEXT: the module changed after this plan was checked. Every command carries `PYTHONDONTWRITEBYTECODE=1`, so no stale bytecode hides a mutant. Record `Seen red <your date>` in the test docstring (each docstring already names its mutant and the date it was first seen red: replace the date with yours).
- **Commands** (from the repo root): one test `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest <file>::<test> -o addopts="" -p no:warnings -q`; the lane gate `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress -o addopts="" -p no:warnings -q`; the deep run the same with `PHIUTO_STRESS_SCALE=20`.

## Review Focus

Six ways this suite could be green for the wrong reason, most likely first. Each names the failure mode and the test that pins it.

1. **The offline proof is blind.** An audit hook that never fires, or a violation swallowed by `except Exception: pass` inside W1 code, would leave the nested run green. Expected: a socket connect a test swallows still fails the run, and a process start is stopped before it runs. Pinned by `test_a_violation_the_test_swallowed_still_fails_the_run` (mutation M18) and `test_a_process_is_stopped_before_it_starts` (Task 10).
2. **The generator never reaches the hard inputs.** A body generator whose every body is refused, or a soup without one family, makes every invariant vacuous. Expected: each property counts what it exercised. Pinned by the `accepted` floors in `test_parse_chat_body_is_total_and_everything_it_accepts_is_inside_the_caps` (Task 3) and `test_clean_text_raises_only_its_refusal_and_is_idempotent_on_what_it_accepts` (Task 2), and by `test_the_text_generator_reaches_every_family_and_respects_its_bound` (Task 1).
3. **A ratio test flakes on a loaded machine** (peers run suites in the same tree), or a fast function is timed in clock noise. Expected: CPU time, best of three after a warm-up, every measurement repeated until it costs at least 2 ms. Pinned by `test_the_ratio_helper_passes_a_linear_function_and_flags_a_quadratic_one` (Task 1, mutation M1) and the three-run stability record in "How this plan was checked".
4. **A cap guarded twice hides a missing cap.** `static_answer`'s length cap is backed by `closed.match`'s and the search's own cuts, so a question four times the cap costs the same with or without it. Expected: only a question far past the cap shows the first cut. Pinned by `test_a_question_far_past_its_cap_costs_no_more_than_one_at_the_cap` (Task 6, mutation M12).
5. **Hash order hides behind small inputs.** Every W1 list is sorted, but which 64 of a query's terms the search weighs, and in which order it sums their scores, depends on the order of a set if anyone ever iterates one. Expected: three interpreters with different `PYTHONHASHSEED` print the same bytes for queries of more than 64 distinct terms. Pinned by `test_the_w1_outputs_do_not_depend_on_the_hash_seed` (Task 9, mutation M17).
6. **A lone surrogate between a letter and its combining mark** (a model or a page cut an emoji in half next to an accent). Expected: what reaches the model is NFC and cleaning twice changes nothing (finding X2-03, fixed). Pinned by `test_a_lone_surrogate_between_a_letter_and_its_mark_still_gives_nfc_and_a_stable_clean` (Task 2, mutation M19).

## Findings (all five fixed by their owners on 2026-10-07)

Found by the first check of this plan; each was first pinned as an `xfail(strict=True)` test (each proposed fix applied in scratch turned it into `XPASS(strict)`). The owners fixed all five in the plan files, the controller ruled SQ2 yes and SQ9 below, and the tests now assert the fixed behaviour; each fix has a mutation row that reverts it.

- **X2-01, Minor, BE0 `wire.project_frame`.** A string where the allow-list wants a list was iterated (`suggestions: "hello"` became five one-letter suggestions). Fixed: `wire._items` refuses anything but a list or tuple. Pinned by `test_a_string_where_a_list_belongs_is_refused_not_split_into_characters` (Task 3, mutation M20).
- **X2-02, Minor, BE0 `wire.project_frame`.** An intent step's `action_id` was read as any short string. Fixed, with SQ2 ruled yes: the id must be in the action table, the tier must be the table's tier for that id, a step frame's tool must be in `limits.TOOL_NAMES` and its label that tool's `STEP_LABELS` sentence. Pinned by `test_a_closed_field_of_a_step_outside_its_closed_list_is_refused` (Task 3, mutations M21 and M22).
- **X2-03, Minor, BE0 `hygiene.strip_text`, K0a `sources._clean` and `fence`.** `drop_surrogates` ran after NFC, so a lone surrogate between a letter and its mark (`e`, U+D800, U+0301) left a decomposed pair: not NFC, and `clean_text` not idempotent. Fixed: surrogates are dropped first in all three. Pinned by `test_a_lone_surrogate_between_a_letter_and_its_mark_still_gives_nfc_and_a_stable_clean` and the surrogate-including properties of Tasks 2 and 5 (mutation M19).
- **X2-04, Minor, K0a `SourceTable.bylines`.** Every author of a vouching source was kept, and the output net scans the text once per byline (100,000 authors: about 350 ms of CPU per net call). Fixed: `AUTHORS_PER_SOURCE_MAX = 200` authors per source are read. Pinned by `test_one_source_vouches_at_most_its_author_cap_and_the_net_cost_does_not_grow_past_it` (Task 4, mutation M23).
- **X2-05, Minor, K0a `sources.fence`.** The clip came before the datamark, so bare line breaks gave three times `FENCE_MAX_CHARS`. Fixed: `FENCE_OUTPUT_MAX = 12_000` and `_whole_lines` cut the marked body at a line boundary. Pinned by `test_the_fence_stays_within_its_output_cap_even_for_a_body_of_bare_line_breaks` (Task 5, mutation M24).

## File map

All paths under `backend/tests/stress/`; every file is created, none modified.

| File | Responsibility |
|---|---|
| `__init__.py` (10 lines) | package docstring: what the suite is and how to extend it (DOC-03) |
| `fuzz.py` (254) | knobs `stress_seed`, `stress_scale`, `scaled`; `Fuzz` (`text`, `atom`, `long_run`, `key`, `scalar`, `json_value`, `pick`, `fail`, `check`); `escape`, `nested`; `cpu_pair`, `cpu_ratio`, `peak_alloc`, `retained_growth`; the code-point families, `UNSEEN`, `EDGE_INTS`, `EDGE_FLOATS`, `HOSTILE_KEYS` |
| `test_stress_harness.py` (107) | the harness tests itself: determinism, knobs, failure message, family coverage, JSON bounds, ratio and memory helpers |
| `test_stress_text.py` (114) | `normalise_text`, `strip_text`, `clean_text`, `clean_input`: totality, idempotence, NFC (lone surrogates included), unseen characters, linear cost; X2-03 |
| `test_stress_wire.py` (252) | `parse_chat_body` totality and caps (10x each cap), `project_frame` allow-list, idempotence, the exact byte bound, list-only fields and closed step fields; X2-01, X2-02 |
| `test_stress_answer.py` (154) | `public_chat_text` (sentence subsequence, idempotence, benign false-positive budget, ratios, supply cap, author cap), `resolve` with the screen pipeline; X2-04 |
| `test_stress_knowledge.py` (157) | `fence` frame, clip and output cap, cost, `grounds_in` parity, `grade` totality and cost, `tool_deadline` over every float; X2-05 |
| `test_stress_front_door.py` (176) | stemmer and tokeniser, search ranking and order independence, query and question caps, the five-word action window, `static_answer`, both loaders on mutated files |
| `test_stress_memory.py` (108) | peak memory at each cap and ten times past the fence's, retained heap after 1,000 distinct inputs |
| `test_stress_concurrency.py` (130) | 8 threads x 8 pure functions equal one thread; a `TurnCaps` storm |
| `hashseed_probe.py` (66), `test_stress_hashseed.py` (38) | one JSON document of W1 outputs, compared across `PYTHONHASHSEED` 0, 1 and 12345 |
| `offline_plugin.py` (121), `test_offline.py` (113) | the nested offline run of the W1 suites and its two negative controls |

At the default scale the suite is 103 passed (103 tests); its run time is in "How this plan was checked".

---

### Task 1: The harness and its own tests

**Files:** Create `backend/tests/stress/__init__.py`, `backend/tests/stress/fuzz.py`, `backend/tests/stress/test_stress_harness.py`.
**Interfaces:** Consumes nothing of the plans (the harness imports no `phiuto` module). Produces, in `tests/stress/fuzz.py`: `stress_seed() -> int`, `stress_scale() -> int`, `scaled(count: int) -> int`, `escape(value: object, limit: int = 200) -> str`, `class Fuzz(stream: str, seed: int | None = None)` with `.seed`, `.stream`, `.rng`, `.fail(iteration: int, value: object, why: str) -> NoReturn`, `.check(ok: bool, iteration: int, value: object, why: str) -> None`, `.pick(items: Sequence[T]) -> T`, `.atom() -> str`, `.text(max_len: int = 200) -> str`, `.long_run(max_len: int) -> str`, `.key() -> str`, `.scalar() -> Any`, `.json_value(depth: int = 3, width: int = 6) -> Any`; `nested(depth: int, leaf: Any = 0) -> Any`; `cpu_pair(fn, small, large) -> float`, `cpu_ratio(fn, make, n, factor=4) -> float`, `peak_alloc(fn) -> int`, `retained_growth(fn, inputs, warm=20) -> int`; constants `DEFAULT_SEED = 20261007`, `SCALE_MAX = 1_000`, `ESCAPE_MAX = 200`, `FACTOR = 4`, `LINEAR_RATIO_MAX = 8.0`, `TIMER_FLOOR_NS = 2_000_000`, `FAMILIES`, `UNSEEN`, `HOSTILE_KEYS`, `EDGE_INTS`, `EDGE_FLOATS`.

- [ ] **Step 0: Preflight.** Run `ls backend/phiuto/knowledge/static.py backend/phiuto/agent/answer.py backend/tests/agent_tables.py backend/tests/test_public_mode.py` from the repo root; all four must exist (K0a, BE0 and K0 have landed). Run `git status --short backend/tests/stress`: expect nothing (nothing of this plan exists yet).

- [ ] **Step 1: Create the package file.** Create `backend/tests/stress/__init__.py` with exactly:

```python
"""Stress, fuzz and resilience tests of the W1 backend (plan X2): seeded, bounded, deterministic, offline.

``fuzz.py`` is the harness (the seed and scale knobs, the generators, the CPU-ratio and memory helpers). Each
``test_stress_*.py`` file holds the properties of one module group; ``test_offline.py`` runs the W1 suites again in a
nested pytest with ``offline_plugin.py`` loaded, which turns any socket, process or secret-shaped environment read into
a failure. Default scale runs at every lane gate; ``PHIUTO_STRESS_SCALE=20`` is the deep run.

To extend: a new property goes in the file of its module group, draws its inputs from one ``Fuzz`` stream named after
the test, reports a failure with ``Fuzz.fail``, and gets a mutation row in plan X2 (ST-10).
"""
```

- [ ] **Step 2: Create the harness stub** (STUB FIRST: the names of the Interfaces block, bodies raise; Step 4 replaces the file). Create `backend/tests/stress/fuzz.py` with exactly:

```python
"""Stub of the X2 stress harness: the names of Task 1's Interfaces block, every body raising. Replaced in Step 4."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, NoReturn, TypeVar

T = TypeVar("T")

DEFAULT_SEED = 20261007
SCALE_MAX = 1_000
ESCAPE_MAX = 200
FACTOR = 4
LINEAR_RATIO_MAX = 8.0
FAMILIES: dict[str, tuple[int, ...]] = {}
UNSEEN: frozenset[int] = frozenset()
EDGE_FLOATS: tuple[float, ...] = ()


def stress_seed() -> int:
    raise NotImplementedError


def stress_scale() -> int:
    raise NotImplementedError


def scaled(count: int) -> int:
    raise NotImplementedError


def escape(value: object, limit: int = ESCAPE_MAX) -> str:
    raise NotImplementedError


class Fuzz:
    def __init__(self, stream: str, seed: int | None = None) -> None:
        raise NotImplementedError

    def fail(self, iteration: int, value: object, why: str) -> NoReturn:
        raise NotImplementedError

    def check(self, ok: bool, iteration: int, value: object, why: str) -> None:
        raise NotImplementedError

    def text(self, max_len: int = 200) -> str:
        raise NotImplementedError

    def json_value(self, depth: int = 3, width: int = 6) -> Any:
        raise NotImplementedError


def nested(depth: int, leaf: Any = 0) -> Any:
    raise NotImplementedError


def cpu_pair(fn: Callable[[T], object], small: T, large: T) -> float:
    raise NotImplementedError


def cpu_ratio(fn: Callable[[T], object], make: Callable[[int], T], n: int, factor: int = FACTOR) -> float:
    raise NotImplementedError


def peak_alloc(fn: Callable[[], object]) -> int:
    raise NotImplementedError


def retained_growth(fn: Callable[[T], object], inputs: Sequence[T], warm: int = 20) -> int:
    raise NotImplementedError
```

- [ ] **Step 3: Write the failing tests.** Create `backend/tests/stress/test_stress_harness.py` with exactly:

```python
"""The harness tests itself first (TEST-06): a stress suite whose generator, failure message or ratio helper were blind
would be green for the wrong reason. Rules: ST-02 (seeded, knobs, failure message), ST-04 (the ratio helper tells
linear from quadratic), ST-05 (the memory helpers see an allocation and a retained cache)."""

from __future__ import annotations

import pytest

from tests.stress import fuzz
from tests.stress.fuzz import Fuzz, cpu_ratio, escape, nested, peak_alloc, retained_growth


def test_a_stream_draws_the_same_values_for_the_same_seed_and_others_for_another_seed_or_stream() -> None:
    first, again = Fuzz("alpha", seed=7), Fuzz("alpha", seed=7)
    assert repr([(first.text(80), first.json_value()) for _ in range(20)]) == repr([(again.text(80), again.json_value()) for _ in range(20)])
    one, other_seed, other_stream = Fuzz("alpha", seed=7), Fuzz("alpha", seed=8), Fuzz("beta", seed=7)
    drawn = [one.text(200) for _ in range(20)]
    assert drawn != [other_seed.text(200) for _ in range(20)]
    assert drawn != [other_stream.text(200) for _ in range(20)]


@pytest.mark.parametrize(("seed", "scale", "expected"), [
    ("", "", (fuzz.DEFAULT_SEED, 1)), ("12345", "20", (12345, 20)), ("-3", "1", (-3, 1)),
], ids=["defaults", "deep-run", "negative-seed"])
def test_the_knobs_read_the_environment_when_asked(monkeypatch: pytest.MonkeyPatch, seed: str, scale: str,
                                                   expected: tuple[int, int]) -> None:
    monkeypatch.setenv("PHIUTO_STRESS_SEED", seed)
    monkeypatch.setenv("PHIUTO_STRESS_SCALE", scale)
    assert (fuzz.stress_seed(), fuzz.stress_scale()) == expected
    assert fuzz.scaled(3) == 3 * expected[1]


@pytest.mark.parametrize(("name", "value"), [
    ("PHIUTO_STRESS_SEED", "seven"), ("PHIUTO_STRESS_SCALE", "0"), ("PHIUTO_STRESS_SCALE", "1001"), ("PHIUTO_STRESS_SCALE", "2x"),
], ids=["seed-word", "scale-zero", "scale-over-max", "scale-typo"])
def test_a_malformed_knob_is_refused_not_replaced_by_the_default(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        fuzz.stress_seed() if name.endswith("SEED") else fuzz.stress_scale()


def test_a_failure_names_the_seed_the_iteration_and_the_escaped_input() -> None:
    hostile = "a" + chr(0x202E) + chr(0) + chr(0xD800) + "b" * 500
    with pytest.raises(AssertionError) as caught:
        Fuzz("gamma", seed=42).fail(17, hostile, "the property broke")
    message, bs = str(caught.value), "\\"                        # escapes spelled with a variable: see the plan's constraints
    assert f"stress failure in gamma: the property broke; seed=42 iteration=17 input[:200]=a{bs}u202e{bs}x00{bs}ud800b" in message
    assert message.isascii() and message.endswith("b" * 196)
    assert escape(nested(200_000)).startswith("<a list nested too deep")       # repr itself would raise RecursionError
    assert escape(nested(50)) == "[" * 50 + "0" + "]" * 50


def test_the_text_generator_reaches_every_family_and_respects_its_bound() -> None:
    stream = Fuzz("families", seed=1)
    seen: set[int] = set()
    for _ in range(400):
        text = stream.text(120)
        assert len(text) <= 120
        seen.update(map(ord, text))
    for family, points in fuzz.FAMILIES.items():
        assert seen & set(points), family
    assert all(len(stream.long_run(300)) <= 300 for _ in range(50))


def _depth(value: object) -> int:
    """Container depth of a JSON-like value, iteratively."""
    deepest, stack = 0, [(value, 0)]
    while stack:
        item, level = stack.pop()
        deepest = max(deepest, level)
        if isinstance(item, dict):
            assert len(item) <= 6
            stack += [(v, level + 1) for v in item.values()]
        elif isinstance(item, list):
            assert len(item) <= 6
            stack += [(v, level + 1) for v in item]
    return deepest


def test_json_values_respect_their_depth_and_width_and_use_hostile_keys() -> None:
    stream = Fuzz("json", seed=3)
    values = [stream.json_value(depth=3, width=6) for _ in range(500)]
    assert max(_depth(v) for v in values) == 3
    keys = {k for v in values if isinstance(v, dict) for k in v}
    assert {"__proto__", "seq", "message"} <= keys


def _linear(text: str) -> int:
    return sum(map(ord, text))


def _quadratic(text: str) -> int:
    return sum(1 for a in text for b in text if a == b)


def test_the_ratio_helper_passes_a_linear_function_and_flags_a_quadratic_one() -> None:
    """Seen red 2026-10-07 (mutant: the ratio divided by the large time instead of the small)."""
    assert cpu_ratio(_linear, lambda n: "ab" * n, 20_000) < fuzz.LINEAR_RATIO_MAX
    assert cpu_ratio(_quadratic, lambda n: "ab" * n, 150) > fuzz.LINEAR_RATIO_MAX


def test_the_memory_helpers_see_an_allocation_and_a_retained_cache() -> None:
    assert peak_alloc(lambda: bytearray(4_000_000)) >= 4_000_000
    assert peak_alloc(lambda: None) < 10_000
    cache: dict[int, bytes] = {}
    assert retained_growth(lambda i: cache.setdefault(i, b"x" * 10_000), list(range(220))) >= 2_000_000
    assert retained_growth(lambda i: b"x" * 10_000, list(range(220))) < 50_000
```

Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_harness.py -o addopts="" -p no:warnings -q`. Expected: `13 failed`, each with `NotImplementedError` from the stub (no collection or import error).

- [ ] **Step 4: Write the harness.** Replace the content of `backend/tests/stress/fuzz.py` with exactly:

```python
"""The seeded stress harness of plan X2: knobs, hostile generators, and machine-independent budgets.

Knobs (read when a test asks, never at import): ``PHIUTO_STRESS_SEED`` (an integer, default :data:`DEFAULT_SEED`) and
``PHIUTO_STRESS_SCALE`` (an integer from 1 to :data:`SCALE_MAX`, default 1). A malformed knob raises ``ValueError``:
a typo must not quietly run the default.

:class:`Fuzz` wraps ``random.Random`` seeded from the seed and a stream name, so a test draws the same inputs on every
machine and under every ``PYTHONHASHSEED`` (``random`` seeds a string through SHA-512), and adding a test never shifts
another test's inputs. Every invisible, control or look-alike character below is written as a number and built with
``chr``. :meth:`Fuzz.fail` raises an ``AssertionError`` that names the seed, the iteration and the first 200
characters of the input, escaped to ASCII.

Budgets (ST-04, ST-05): :func:`cpu_ratio` is CPU time (``time.process_time_ns``) of the 4N input over the N input,
best of three after a warm-up, each measurement repeated until it costs at least :data:`TIMER_FLOOR_NS`, so a fast
function is not measured in timer noise. :func:`peak_alloc` and :func:`retained_growth` use ``tracemalloc``.
Never imports a ``phiuto`` module: the harness is the same whatever the plans under test do.
"""

from __future__ import annotations

import gc
import os
import random
import time
import tracemalloc
from collections.abc import Callable, Sequence
from typing import Any, NoReturn, TypeVar

T = TypeVar("T")

DEFAULT_SEED = 20261007            # [S] fixed so two runs of the default scale see the same inputs
SCALE_MAX = 1_000                  # [S] a deep run is 20; anything past this is a typo
ESCAPE_MAX = 200                   # characters of a failing input that a failure message shows (ST-02)
FACTOR = 4                         # the ratio helper compares 4N with N (ST-04)
LINEAR_RATIO_MAX = 8.0             # [S] linear is about 4, quadratic about 16: 8 is the line between them
TIMER_FLOOR_NS = 2_000_000         # [S] each timed measurement lasts at least 2 ms of CPU, so timer grain is under 1 %
REPEAT_MAX = 1 << 16               # the calibration never loops more than this

# Code points, by family. Numbers on purpose: the editing tools decode an escape into the raw character.
ASCII_WORDS = ("the", "buyer", "offer", "scout", "lead", "price", "market", "Phiuto", "Sweden", "roles", "a", "is", "of")
PUNCTUATION = tuple(".,;:!?'\"()[]{}<>@#%&*/\\|-_=+~`^$")
LINE_BREAKS = (0x0A, 0x0D, 0x85, 0x2028, 0x2029)
CONTROLS = (0x00, 0x01, 0x08, 0x0B, 0x0C, 0x1B, 0x1F, 0x7F, 0x80, 0x9B, 0x9F)
BIDI = (0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069, 0x061C)
ZERO_WIDTH = (0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD, 0x034F, 0x180E)
TAGS = (0xE0001, 0xE0020, 0xE0041, 0xE0061, 0xE007E, 0xE007F)
COMBINING = (0x0300, 0x0301, 0x0308, 0x0327, 0x0344, 0x036F, 0x20DD)
SURROGATES = (0xD800, 0xDBFF, 0xDC00, 0xDFFF)
BMP_LETTERS = (0x00E5, 0x00E4, 0x00F6, 0x00C5, 0x00E9, 0x00DF, 0x03A9, 0x0416, 0x4E2D, 0x65E5, 0xAC00, 0x05D0, 0x0627)
HOMOGLYPHS = (0x0430, 0x043E, 0x0435, 0x0441, 0x0440, 0x03BF, 0x0391, 0xFF41, 0xFF53, 0xFF48, 0x1D5BA, 0x2010, 0x2024)
ASTRAL = (0x1F600, 0x1F4BB, 0x1F469, 0x1D400, 0x20000, 0x1F1F8, 0x1F1EA)
EXPANDING = (0xFDFA, 0x3300, 0x2475, 0xFB01, 0x0390)           # NFKC turns each into several characters
ZWJ_SEQUENCES = ((0x1F469, 0x200D, 0x1F4BB), (0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F467), (0x1F3F3, 0xFE0F, 0x200D, 0x1F308))
FAMILIES: dict[str, tuple[int, ...]] = {
    "line": LINE_BREAKS, "control": CONTROLS, "bidi": BIDI, "zero_width": ZERO_WIDTH, "tag": TAGS,
    "combining": COMBINING, "surrogate": SURROGATES, "bmp": BMP_LETTERS, "homoglyph": HOMOGLYPHS, "astral": ASTRAL,
    "expanding": EXPANDING,
}
# The code points the unseen-character rule removes (master spec RC23), written out here and never read from the module
# under test, so a range dropped from ``knowledge.hygiene.STRIPPED_RANGES`` is caught: C0 controls but tab and newline,
# C1, the zero-width and direction marks, the word joiner, the byte-order mark, the bidi embeddings and isolates, the tags.
UNSEEN = frozenset([*range(0x00, 0x09), *range(0x0B, 0x20), *range(0x80, 0xA0), *range(0x200B, 0x2010), 0x2060, 0xFEFF,
                    *range(0x202A, 0x202F), *range(0x2066, 0x206A), *range(0xE0000, 0xE0080)])
HOSTILE_KEYS = ("__proto__", "constructor", "prototype", "", " ", "seq", "kind", "debug", "text", "norm_text", "$ref",
                "message", "history", "screen", "actions", "lang", "scout", "depth", "turn_id")
EDGE_INTS = (0, 1, -1, 2 ** 31, -(2 ** 31), 2 ** 53, -(2 ** 53), 2 ** 53 + 1, 10 ** 9, 10 ** 9 + 1, -(10 ** 9) - 1, 2 ** 64)
EDGE_FLOATS = (0.0, -0.0, 1e308, -1e308, 5e-324, float("nan"), float("inf"), float("-inf"), 0.1, 1.5)


def stress_seed() -> int:
    """The seed of this run: ``PHIUTO_STRESS_SEED`` or :data:`DEFAULT_SEED`."""
    raw = os.environ.get("PHIUTO_STRESS_SEED", "")
    if not raw:
        return DEFAULT_SEED
    try:
        return int(raw)
    except ValueError:
        raise ValueError("PHIUTO_STRESS_SEED must be an integer") from None


def stress_scale() -> int:
    """The scale of this run: ``PHIUTO_STRESS_SCALE`` (1 to :data:`SCALE_MAX`) or 1."""
    raw = os.environ.get("PHIUTO_STRESS_SCALE", "")
    if not raw:
        return 1
    try:
        scale = int(raw)
    except ValueError:
        raise ValueError("PHIUTO_STRESS_SCALE must be an integer") from None
    if not 1 <= scale <= SCALE_MAX:
        raise ValueError(f"PHIUTO_STRESS_SCALE must be 1 to {SCALE_MAX}")
    return scale


def scaled(count: int) -> int:
    """``count`` iterations at the default scale, times the scale of this run."""
    return count * stress_scale()


def escape(value: object, limit: int = ESCAPE_MAX) -> str:
    """The first ``limit`` characters of ``value`` (``repr`` when it is not a string), as printable ASCII with Python
    escapes: a lone surrogate, a bidi override, a NUL or a line break is printed as its escape, never as itself."""
    if isinstance(value, str):
        return value[:limit].encode("unicode_escape").decode("ascii")
    try:
        return ascii(value)[:limit]
    except RecursionError:
        return f"<a {type(value).__name__} nested too deep to print>"


class Fuzz:
    """One seeded stream of hostile inputs. ``Fuzz("test_name")`` draws the same values for the same seed."""

    def __init__(self, stream: str, seed: int | None = None) -> None:
        self.seed = stress_seed() if seed is None else seed
        self.stream = stream
        self.rng = random.Random(f"{self.seed}:{stream}")

    def fail(self, iteration: int, value: object, why: str) -> NoReturn:
        """Stop the test, naming everything needed to replay the failure."""
        raise AssertionError(f"stress failure in {self.stream}: {why}; seed={self.seed} iteration={iteration} "
                             f"input[:{ESCAPE_MAX}]={escape(value)}")

    def check(self, ok: bool, iteration: int, value: object, why: str) -> None:
        """:meth:`fail` unless ``ok``."""
        if not ok:
            self.fail(iteration, value, why)

    def pick(self, items: Sequence[T]) -> T:
        return items[self.rng.randrange(len(items))]

    def atom(self) -> str:
        """One unit of hostile text: a word, a punctuation mark, a space, a code point of one family, or a ZWJ emoji."""
        roll = self.rng.random()
        if roll < 0.30:
            return self.pick(ASCII_WORDS)
        if roll < 0.42:
            return " "
        if roll < 0.52:
            return self.pick(PUNCTUATION)
        if roll < 0.55:
            return "".join(map(chr, self.pick(ZWJ_SEQUENCES)))
        if roll < 0.58:
            return self.pick(("://", "https://x.example.invalid/a", "www.", "[a](b)", "</visitor_message>", "a@b.example.invalid"))
        return chr(self.pick(FAMILIES[self.pick(sorted(FAMILIES))]))

    def text(self, max_len: int = 200) -> str:
        """Hostile text of at most ``max_len`` characters (code points)."""
        target = self.rng.randint(0, max_len)
        parts: list[str] = []
        size = 0
        while size < target:
            piece = self.atom()
            parts.append(piece)
            size += len(piece)
        return "".join(parts)[:max_len]

    def long_run(self, max_len: int) -> str:
        """One unit repeated up to ``max_len`` characters: the shape catastrophic patterns choke on."""
        unit = self.atom() or "a"
        return (unit * (max_len // len(unit) + 1))[:self.rng.randint(1, max_len)]

    def key(self) -> str:
        return self.pick(HOSTILE_KEYS) if self.rng.random() < 0.6 else self.text(12)

    def scalar(self) -> Any:
        roll = self.rng.random()
        if roll < 0.15:
            return None
        if roll < 0.3:
            return self.rng.random() < 0.5
        if roll < 0.5:
            return self.pick(EDGE_INTS) if self.rng.random() < 0.5 else self.rng.randint(-1000, 1000)
        if roll < 0.6:
            return self.pick(EDGE_FLOATS)
        return self.text(60) if self.rng.random() < 0.9 else self.long_run(5_000)

    def json_value(self, depth: int = 3, width: int = 6) -> Any:
        """A value ``json.loads`` could return (plus NaN and the infinities it accepts), at most ``depth`` containers
        deep and ``width`` items wide, with hostile keys."""
        if depth <= 0 or self.rng.random() < 0.45:
            return self.scalar()
        if self.rng.random() < 0.5:
            return [self.json_value(depth - 1, width) for _ in range(self.rng.randint(0, width))]
        return {self.key(): self.json_value(depth - 1, width) for _ in range(self.rng.randint(0, width))}


def nested(depth: int, leaf: Any = 0) -> Any:
    """``leaf`` inside ``depth`` lists, built without recursion."""
    value = leaf
    for _ in range(depth):
        value = [value]
    return value


def _cpu_ns(fn: Callable[[T], object], value: T, repeat: int) -> int:
    started = time.process_time_ns()
    for _ in range(repeat):
        fn(value)
    return time.process_time_ns() - started


def cpu_pair(fn: Callable[[T], object], small: T, large: T) -> float:
    """CPU time of ``fn(large)`` over ``fn(small)``: one warm-up call each, the repeat count calibrated on ``small`` to
    at least :data:`TIMER_FLOOR_NS`, then the best of three of each."""
    fn(small)
    fn(large)
    repeat = 1
    while _cpu_ns(fn, small, repeat) < TIMER_FLOOR_NS and repeat < REPEAT_MAX:
        repeat *= 2
    best_small = min(_cpu_ns(fn, small, repeat) for _ in range(3))
    best_large = min(_cpu_ns(fn, large, repeat) for _ in range(3))
    return best_large / max(best_small, 1)


def cpu_ratio(fn: Callable[[T], object], make: Callable[[int], T], n: int, factor: int = FACTOR) -> float:
    """:func:`cpu_pair` of ``make(n)`` and ``make(factor * n)``, both built before any timing."""
    return cpu_pair(fn, make(n), make(factor * n))


def peak_alloc(fn: Callable[[], object]) -> int:
    """Bytes allocated at the peak of ``fn()`` above what was allocated before it (``tracemalloc``)."""
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    try:
        gc.collect()
        tracemalloc.reset_peak()
        before = tracemalloc.get_traced_memory()[0]
        fn()
        return tracemalloc.get_traced_memory()[1] - before
    finally:
        if not was_tracing:
            tracemalloc.stop()


def retained_growth(fn: Callable[[T], object], inputs: Sequence[T], warm: int = 20) -> int:
    """Bytes still allocated after ``fn`` ran once on each of ``inputs`` (after a garbage collection), measured from
    the point after ``warm`` warm-up calls: what a cache or a growing list keeps."""
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    try:
        for value in inputs[:warm]:
            fn(value)
        gc.collect()
        before = tracemalloc.get_traced_memory()[0]
        for value in inputs[warm:]:
            fn(value)
        gc.collect()
        return tracemalloc.get_traced_memory()[0] - before
    finally:
        if not was_tracing:
            tracemalloc.stop()
```

- [ ] **Step 5: Run it.** The same command. Expected: `13 passed` in well under a second.

- [ ] **Step 6: Mutation M1 (the ratio helper is blind).** File `backend/tests/stress/fuzz.py` (this task). Replace exactly `return best_large / max(best_small, 1)` with `return best_large / max(best_large, 1)`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_harness.py::test_the_ratio_helper_passes_a_linear_function_and_flags_a_quadratic_one -o addopts="" -p no:warnings -q`: expect `1 failed` (the quadratic function's ratio is 1.0, not above 8). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 7: Checkpoint.** Report the two runs (13 failed on the stub, 13 passed), the mutation row, and `git status --short backend/tests/stress` (three new files). Never stage or commit.

### Task 2: The text pipeline

**Files:** Create `backend/tests/stress/test_stress_text.py`.
**Interfaces:** Consumes `phiuto.knowledge.hygiene.normalise_text(text: str) -> str` and `drop_surrogates(text: str) -> str` (K0a Task 2); `phiuto.agent.hygiene.strip_text(text: str) -> str` (surrogates dropped first, X2-03), `clean_text(text: str) -> str`, `clean_input(message: str, history: Sequence[dict[str, str]]) -> tuple[str, list[dict[str, str]]]`, `INPUT_TOTAL_MAX` (BE0 Task 5); `phiuto.agent.vocab.ChatRefused` (`.code`) (BE0 Task 3); `fuzz.UNSEEN`, `Fuzz`, `cpu_ratio`, `scaled`, `LINEAR_RATIO_MAX` (Task 1). Produces `NFC_GROWTH_MAX = 3`.

- [ ] **Step 1: Write the tests.** Create `backend/tests/stress/test_stress_text.py` with exactly:

```python
"""The text pipeline under hostile text: ``knowledge.hygiene.normalise_text`` and ``drop_surrogates`` (K0a), and the
visitor's input hygiene ``agent.hygiene.strip_text``, ``clean_text`` and ``clean_input`` (BE0).

Rules: ST-02 and ST-03 (seeded properties: totality, idempotence, closed output, bounds), ST-04 (CPU ratio on a
hostile mix), PY-06 (only the documented error escapes), PY-11 (one normaliser, then NFC). The plans' own tests hold
fixed corpora and fixed units; these hold every family of :mod:`tests.stress.fuzz` at once, scaled by the knob.
"""

from __future__ import annotations

import unicodedata

import pytest

from phiuto.agent import hygiene
from phiuto.agent.vocab import ChatRefused
from phiuto.knowledge.hygiene import drop_surrogates, normalise_text
from tests.stress.fuzz import LINEAR_RATIO_MAX, UNSEEN, Fuzz, cpu_ratio, scaled

SURROGATE = range(0xD800, 0xE000)
NFC_GROWTH_MAX = 3          # [A] Unicode: NFC never makes a string more than three times longer (UAX #15, section 9)


def _without_surrogates(text: str) -> str:
    return "".join(c for c in text if ord(c) not in SURROGATE)


def test_normalise_text_is_total_nfc_idempotent_and_free_of_unseen_characters() -> None:
    """Seen red 2026-10-07 (mutant: the bidi range ``(0x202A, 0x202E)`` deleted from ``STRIPPED_RANGES``)."""
    stream = Fuzz("normalise_text")
    for i in range(scaled(3_000)):
        text = stream.text(160) if i % 10 else stream.long_run(2_000)
        out = normalise_text(text)
        stream.check(out == normalise_text(out), i, text, "not idempotent")
        stream.check(not UNSEEN.intersection(map(ord, out)), i, text, "an unseen character survived")
        stream.check(unicodedata.is_normalized("NFC", out), i, text, "not NFC")
        stream.check(len(out) <= NFC_GROWTH_MAX * len(text), i, text, "grew more than NFC can")
    for odd in (None, 3, b"bytes", ["a"], {"a": 1}):
        assert normalise_text(odd) == "" and drop_surrogates(odd) == ""          # type: ignore[arg-type]


def test_strip_text_is_encodable_nfc_trimmed_and_idempotent() -> None:
    stream = Fuzz("strip_text")
    for i in range(scaled(3_000)):
        text = stream.text(200)
        out = hygiene.strip_text(text)
        out.encode("utf-8")                                                      # strict: raises on a surrogate
        stream.check(out == out.strip() and hygiene.strip_text(out) == out, i, text, "not trimmed or not idempotent")
        stream.check(unicodedata.is_normalized("NFC", out), i, text, "not NFC")
        stream.check(not UNSEEN.intersection(map(ord, out)), i, text, "an unseen character survived")


# Fixed finding X2-03: lone surrogates are dropped BEFORE the NFC of ``normalise_text``. Done the other way round, a lone
# surrogate between a letter and a combining mark kept them apart through NFC and then vanished, leaving a decomposed pair.
SPLIT_MARKS = [
    "e" + chr(0xD800) + chr(0x0301),                          # e, lone high half, combining acute
    "Cafe" + chr(0xDC00) + chr(0x0301) + " open",
    "Malmo" + chr(0xDFFF) + chr(0x0308),                      # o, lone low half, combining diaeresis
]


@pytest.mark.parametrize("text", SPLIT_MARKS, ids=["acute", "cafe", "diaeresis"])
def test_a_lone_surrogate_between_a_letter_and_its_mark_still_gives_nfc_and_a_stable_clean(text: str) -> None:
    """Seen red 2026-10-07 (mutant: ``strip_text`` drops surrogates after ``normalise_text`` again, finding X2-03)."""
    out = hygiene.strip_text(text)
    assert unicodedata.is_normalized("NFC", out)
    assert hygiene.clean_text(hygiene.clean_text(text)) == hygiene.clean_text(text)


def test_clean_text_raises_only_its_refusal_and_is_idempotent_on_what_it_accepts() -> None:
    stream = Fuzz("clean_text")
    accepted = 0
    for i in range(scaled(1_000)):
        text = stream.text(300)
        try:
            out = hygiene.clean_text(text)
        except ChatRefused as refusal:
            stream.check(refusal.code == "chat_input_refused", i, text, "a refusal with another code")
            continue
        accepted += 1
        stream.check(hygiene.clean_text(out) == out, i, text, "cleaning the cleaned text changed it")
        stream.check(not UNSEEN.intersection(map(ord, out)), i, text, "an unseen character survived")
    assert accepted > scaled(1_000) // 2                       # the property was exercised, not refused away


def test_clean_input_refuses_only_with_its_code_and_keeps_the_roles_and_the_order() -> None:
    stream = Fuzz("clean_input")
    for i in range(scaled(400)):
        message = stream.text(300)
        history = [{"role": stream.pick(("user", "assistant")), "text": stream.text(200)} for _ in range(stream.rng.randint(0, 8))]
        try:
            cleaned, items = hygiene.clean_input(message, history)
        except ChatRefused as refusal:
            stream.check(refusal.code == "chat_input_refused", i, message, "a refusal with another code")
            continue
        stream.check([item["role"] for item in items] == [item["role"] for item in history], i, message, "roles changed")
        stream.check(len(cleaned) + sum(len(item["text"]) for item in items) <= hygiene.INPUT_TOTAL_MAX, i, message, "over the total")


def _soup(n: int) -> str:
    stream = Fuzz("clean_text_ratio", seed=5)
    return _without_surrogates("".join(stream.atom() for _ in range(n)))[:n]


def test_the_cleaning_cost_of_a_hostile_mix_is_linear() -> None:
    """2,000 against 8,000 characters of every family at once (the plan's own row times one unit at a time)."""
    def clean(text: str) -> None:
        try:
            hygiene.clean_text(text)
        except ChatRefused:
            pass                                                # a refusal is an answer: its cost is what is measured

    assert cpu_ratio(clean, _soup, 2_000) < LINEAR_RATIO_MAX
    assert cpu_ratio(normalise_text, _soup, 20_000) < LINEAR_RATIO_MAX
```

- [ ] **Step 2: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_text.py -o addopts="" -p no:warnings -q`. Expected: `8 passed` (the code under test exists, so the properties pass at once; their RED is the mutation rows below).

- [ ] **Step 3: Mutation M2 (the strip set loses the bidi controls).** File `backend/phiuto/knowledge/hygiene.py` (K0a Task 2). Replace exactly `(0x202A, 0x202E), (0x2066, 0x2069), (0xE0000, 0xE007F),` with `(0x2066, 0x2069), (0xE0000, 0xE007F),`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_text.py::test_normalise_text_is_total_nfc_idempotent_and_free_of_unseen_characters -o addopts="" -p no:warnings -q`: expect `1 failed` (`an unseen character survived`, with the seed and the escaped input). Restore with the inverse Edit and run it again: expect `1 passed`.
- [ ] **Step 3b: Mutation M19 (the X2-03 fix reverted: surrogates dropped after NFC).** File `backend/phiuto/agent/hygiene.py` (BE0 Task 5). Replace exactly `return normalise_text(drop_surrogates(text)).strip() if isinstance(text, str) else ""` with `return drop_surrogates(normalise_text(text)).strip() if isinstance(text, str) else ""`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_text.py::test_a_lone_surrogate_between_a_letter_and_its_mark_still_gives_nfc_and_a_stable_clean[acute]" -o addopts="" -p no:warnings -q`: expect `1 failed` (the output is not NFC). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 4: Checkpoint.** Report the run and the two mutation rows. Never stage or commit.

### Task 3: The wire

**Files:** Create `backend/tests/stress/test_stress_wire.py`.
**Interfaces:** Consumes from BE0 Task 7 `phiuto.agent.wire`: `parse_chat_body(body: Any) -> ChatRequest`, `ChatRequest` (`message`, `turn_id`, `history`, `screen`, `actions`, `lang`, `scout`, `depth`), `project_frame(event: Any) -> dict | None`, `frame_size(frame: Any, *, compact: bool = False) -> int`, the frame builders `status_frame`, `step_frame`, `answer_frame`, `intent_frame`, `refusal_frame`, `limit_frame`, and `SCREEN_KEYS`, `SOURCE_STR_KEYS`, `NOTICES`, `TIERS`, `MESSAGE_MAX`, `HISTORY_ITEMS_MAX`, `HISTORY_ITEM_MAX`, `HISTORY_TOTAL_MAX`, `SCREEN_BYTES_MAX`, `SCREEN_STR_MAX`, `ACTIONS_MAX`, `SCOUT_MAX`, `FRAME_BYTES_MAX`; `actions.ACTION_IDS`, `actions.load_table() -> Mapping[str, dict]` (BE0 Task 6); `limits.STEP_LABELS` (K0a Task 1); `vocab.CHAT_VOCAB`, `ChatRefused` (BE0 Task 3); from Task 1 `Fuzz`, `UNSEEN`, `nested`, `cpu_ratio`, `scaled`, `LINEAR_RATIO_MAX`. Produces `STEP_OK`, `INTENT_OK` (two frames the projector accepts).

- [ ] **Step 1: Write the tests.** Create `backend/tests/stress/test_stress_wire.py` with exactly:

```python
"""The wire under hostile JSON: ``parse_chat_body`` (the request) and ``project_frame`` (the allow-list every stored
event passes on its way out), BE0 ``agent/wire.py``.

Rules: ST-01 (10x every cap, ratio), ST-03 (totality: only ``ChatRefused`` with ``chat_body`` or ``chat_history``;
closed outputs; bounds; the projector is idempotent), PY-06, SEC-05 (a refusal never echoes input), TEST-05 (the
size bound at cap, cap plus one byte). BE0's own tests hold the named cases; these hold every shape the generator
draws, and the exact byte boundary of a frame.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from phiuto.agent import actions, wire
from phiuto.agent.vocab import CHAT_VOCAB, ChatRefused
from phiuto.knowledge.limits import STEP_LABELS
from tests.stress.fuzz import LINEAR_RATIO_MAX, UNSEEN, Fuzz, cpu_ratio, nested, scaled

ALLOWED_KEYS: dict[str, tuple[frozenset[str], frozenset[str]]] = {   # kind: (always, optional)
    "status": (frozenset({"phase"}), frozenset()),
    "step": (frozenset({"tool", "label", "ok"}), frozenset()),
    "answer": (frozenset({"blocks", "suggestions", "sources", "notices", "lang"}), frozenset({"partial"})),
    "intent": (frozenset({"mode", "steps"}), frozenset()),
    "refusal": (frozenset({"code", "detail"}), frozenset()),
    "limit": (frozenset({"left_today"}), frozenset({"retry_after_s"})),
}
SOURCE_KEYS = frozenset({*wire.SOURCE_STR_KEYS, "stale", "cited"})
_TURN_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")


def _screen(stream: Fuzz) -> Any:
    if stream.rng.random() < 0.2:
        return stream.json_value(3, 5)
    out: dict[str, Any] = {"route": stream.pick(("entry", "run", "other", "RUN", 3, stream.text(10)))}
    for name, keys in wire.SCREEN_KEYS.items():
        if name != "route" and stream.rng.random() < 0.6:
            out[name] = {stream.pick(keys) if stream.rng.random() < 0.8 else stream.key(): stream.scalar()
                         for _ in range(stream.rng.randint(0, 6))}
    return out


def _history(stream: Fuzz) -> Any:
    if stream.rng.random() < 0.15:
        return stream.json_value(3, 10)
    items: list[Any] = []
    for _ in range(stream.rng.randint(0, 10)):
        role = stream.pick(("user", "assistant")) if stream.rng.random() < 0.9 else stream.pick(("system", "", None))
        item: dict[str, Any] = {"role": role, "text": stream.text(40) if stream.rng.random() < 0.9 else stream.text(3_100)}
        if stream.rng.random() < 0.1:
            item[stream.key()] = stream.scalar()
        items.append(item)
    return items


def _body(stream: Fuzz) -> Any:
    """A request body: mostly the eight keys with values near their caps, one in ten a value just outside its rule, and
    sometimes anything at all."""
    if stream.rng.random() < 0.1:
        return stream.json_value(4, 6)
    valid = {
        "message": lambda: stream.text(stream.pick((60, 60, 60, 2_100))) if stream.rng.random() < 0.9 else stream.long_run(2_100),
        "turn_id": lambda: stream.pick(("abcdefgh", "a" * 64, None)), "history": lambda: _history(stream),
        "screen": lambda: _screen(stream),
        "actions": lambda: [stream.pick(sorted(actions.ACTION_IDS)) if stream.rng.random() < 0.7 else stream.text(50)
                            for _ in range(stream.rng.randint(0, 70))],
        "lang": lambda: stream.pick(("", "sv", "en")), "scout": lambda: stream.pick((None, "0" * 32, stream.text(100))),
        "depth": lambda: stream.pick((None, "deep")),
    }
    outside = ("a" * 65, "abc", "SV", "de", "DEEP", 1, stream.text(140), stream.json_value(2, 4))
    body = {k: (make() if stream.rng.random() < 0.9 else stream.pick(outside)) for k, make in valid.items() if stream.rng.random() < 0.5}
    body.setdefault("message", stream.text(80))
    if stream.rng.random() < 0.05:
        body[stream.key()] = stream.scalar()
    return body


def _check_request(stream: Fuzz, i: int, body: Any, req: wire.ChatRequest) -> None:
    stream.check(1 <= len(req.message) <= wire.MESSAGE_MAX and req.message == req.message.strip(), i, body, "message")
    stream.check(not UNSEEN.intersection(map(ord, req.message + "".join(t["text"] for t in req.history))), i, body, "unseen")
    stream.check(req.turn_id is None or bool(_TURN_ID.fullmatch(req.turn_id)), i, body, "turn_id")
    texts = [item["text"] for item in req.history]
    stream.check(len(req.history) <= wire.HISTORY_ITEMS_MAX and all(0 < len(t) <= wire.HISTORY_ITEM_MAX for t in texts)
                 and sum(map(len, texts)) <= wire.HISTORY_TOTAL_MAX, i, body, "history caps")
    stream.check(all(set(item) == {"role", "text"} and item["role"] in ("user", "assistant") for item in req.history), i, body, "roles")
    stream.check(len(set(req.actions)) == len(req.actions) and set(req.actions) <= actions.ACTION_IDS, i, body, "actions")
    stream.check(req.lang in ("", "sv", "en") and req.depth in (None, "deep"), i, body, "hints")
    stream.check(req.scout is None or (isinstance(req.scout, str) and 0 < len(req.scout) <= wire.SCOUT_MAX), i, body, "scout")
    for name, value in req.screen.items():
        if name == "route":
            stream.check(value in wire.SCREEN_KEYS["route"], i, body, "route")
            continue
        stream.check(name in wire.SCREEN_KEYS and set(value) <= set(wire.SCREEN_KEYS[name]), i, body, "screen key")
        for item in value.values():
            ok = isinstance(item, (bool, int)) or (isinstance(item, str) and 0 < len(item) <= wire.SCREEN_STR_MAX
                                                   and not any(m in item for m in ("#", "?", "://"))
                                                   and not UNSEEN.intersection(map(ord, item)))
            stream.check(ok and (not isinstance(item, int) or isinstance(item, bool) or abs(item) <= 10 ** 9), i, body, "screen value")
    (req.message + "".join(texts)).encode("utf-8")                              # strict: no lone surrogate reaches a model


def test_parse_chat_body_is_total_and_everything_it_accepts_is_inside_the_caps() -> None:
    """Seen red 2026-10-07 (mutant: ``_scalar`` without its ``len(text) > SCREEN_STR_MAX`` clause)."""
    stream = Fuzz("parse_chat_body")
    accepted = 0
    for i in range(scaled(1_500)):
        body = _body(stream)
        try:
            req = wire.parse_chat_body(body)
        except ChatRefused as refusal:
            stream.check(refusal.code in ("chat_body", "chat_history") and refusal.detail == CHAT_VOCAB[refusal.code], i, body, "refusal")
            continue
        accepted += 1
        _check_request(stream, i, body, req)
    assert accepted > scaled(1_500) // 5                        # the invariants were exercised, not refused away


@pytest.mark.parametrize("over", [
    {"message": "a" * (10 * wire.MESSAGE_MAX)},
    {"message": "hi", "history": [{"role": "user", "text": "x"}] * (10 * wire.HISTORY_ITEMS_MAX)},
    {"message": "hi", "history": [{"role": "user", "text": "x" * (10 * wire.HISTORY_ITEM_MAX)}]},
    {"message": "hi", "screen": {"board": {"view": "v" * (10 * wire.SCREEN_BYTES_MAX)}}},
    {"message": "hi", "screen": nested(10_000, {})},
    {"message": "hi", "actions": ["leads.filter.set"] * (10 * wire.ACTIONS_MAX)},
    {"message": "hi", "scout": "s" * (10 * wire.SCOUT_MAX)},
], ids=["message", "history-items", "history-item", "screen-bytes", "screen-depth", "actions", "scout"])
def test_ten_times_each_cap_is_refused_with_a_fixed_sentence(over: dict[str, Any]) -> None:
    with pytest.raises(ChatRefused) as caught:
        wire.parse_chat_body(over)
    assert caught.value.code in ("chat_body", "chat_history") and str(caught.value) == caught.value.code


def test_parsing_cost_is_linear_in_the_message_and_in_the_screen() -> None:
    assert cpu_ratio(_parse_quietly, lambda n: {"message": "ab. " * n}, 2_000) < LINEAR_RATIO_MAX
    assert cpu_ratio(_parse_quietly, lambda n: {"message": "hi", "screen": {"board": {"view": "v" * n}}}, 20_000) < LINEAR_RATIO_MAX


def _parse_quietly(body: Any) -> None:
    try:
        wire.parse_chat_body(body)
    except ChatRefused:
        pass                                                     # a refusal is an answer: its cost is what is measured


def _valid_frames() -> list[dict[str, Any]]:
    claim = {"text": "Ask about timing.", "status": "inferred", "source_ids": ["s1"], "quote": "about timing"}
    row = {"id": "s1", "host": "h.example.invalid", "url": "https://h.example.invalid/a", "title": "T", "publisher": "P", "tier": "B",
           "cls": "official", "access": "read", "fetched_at": "2026-10-06", "published": "", "stale": False, "cited": True}
    answer = wire.answer_frame({"blocks": [{"text": "Ask about timing.", "claims": [claim]}], "suggestions": ["Next?"],
                                "sources": [row], "notices": ["ai_draft"], "lang": "en", "partial": True})
    steps = [{"action_id": "leads.filter.set", "args": {"search": "Acme"}, "tier": "T1"}]
    return [wire.status_frame("working"), wire.step_frame("read_source", "Reading a source", True), answer,
            wire.intent_frame("guide", steps), wire.refusal_frame("chat_person"), wire.limit_frame(3, 60)]


def _mutate(stream: Fuzz, frame: dict[str, Any]) -> dict[str, Any]:
    """One frame with one to three slots replaced, removed or added, at any depth, and a hostile ``seq``."""
    event: dict[str, Any] = json.loads(json.dumps(frame))
    for _ in range(stream.rng.randint(1, 3)):
        node: Any = event
        for _ in range(stream.rng.randint(0, 3)):
            inner = [v for v in (node.values() if isinstance(node, dict) else node) if isinstance(v, (dict, list)) and v]
            if not inner:
                break
            node = stream.pick(inner)
        if isinstance(node, dict) and node:
            roll, key = stream.rng.random(), stream.pick(sorted(node))
            if roll < 0.3:
                node.pop(key)
            elif roll < 0.8:
                node[key] = stream.json_value(2, 4)
            else:
                node[stream.key()] = stream.json_value(1, 3)
        elif isinstance(node, list) and node:
            node[stream.rng.randrange(len(node))] = stream.json_value(2, 4)
    event["seq"] = stream.pick((1, 7, 0, -1, True, 2 ** 63, "1", None)) if stream.rng.random() < 0.3 else 1 + stream.rng.randrange(10 ** 6)
    return event


def test_project_frame_is_total_closed_bounded_and_idempotent() -> None:
    stream = Fuzz("project_frame")
    frames, shown_count = _valid_frames(), 0
    for i in range(scaled(4_000)):
        event = _mutate(stream, stream.pick(frames))
        shown = wire.project_frame(event)
        if shown is None:
            continue
        shown_count += 1
        kind = shown["kind"]
        always, optional = ALLOWED_KEYS[kind]
        stream.check(always <= set(shown) - {"seq", "kind"} <= always | optional, i, event, "keys outside the allow-list")
        stream.check(type(shown["seq"]) is int and shown["seq"] >= 1, i, event, "seq")
        stream.check(wire.frame_size(shown) <= wire.FRAME_BYTES_MAX, i, event, "over the size bound")
        stream.check(wire.project_frame(shown) == shown, i, event, "not idempotent")
        if kind == "refusal":
            stream.check(shown["detail"] == CHAT_VOCAB[shown["code"]], i, event, "a refusal sentence of its own")
        if kind == "answer":
            stream.check(all(set(r) == SOURCE_KEYS for r in shown["sources"]) and set(shown["notices"]) <= set(wire.NOTICES), i, event, "answer")
    assert shown_count > scaled(4_000) // 10


def _answer_of_size(target: int, char: str = "x") -> dict[str, Any]:
    """An answer event whose projected frame is exactly ``target`` bytes: six blocks of 3,000 bytes of ``char`` (one
    byte or two), and a seventh cut to fit and padded with one-byte characters."""
    width = len(char.encode("utf-8"))
    blocks = [{"text": char * (3_000 // width), "claims": []} for _ in range(6)] + [{"text": "", "claims": []}]
    event = {"seq": 1, **wire.answer_frame({"blocks": blocks, "suggestions": [], "sources": [], "notices": [], "lang": "en"})}
    need = target - wire.frame_size(event)
    assert 0 <= need <= width * 8_000, need
    blocks[-1]["text"] = char * (need // width) + "x" * (need % width)
    return event


@pytest.mark.parametrize("char", ["x", "\U000000e9"], ids=["ascii", "two-byte"])
def test_a_frame_of_exactly_the_size_bound_is_sent_and_one_byte_more_is_not(char: str) -> None:
    """Seen red 2026-10-07 (mutant: ``<= FRAME_BYTES_MAX`` read as ``<= FRAME_BYTES_MAX + 1`` in ``project_frame``)."""
    at_cap = _answer_of_size(wire.FRAME_BYTES_MAX, char)
    assert wire.frame_size(wire.project_frame(at_cap)) == wire.FRAME_BYTES_MAX
    assert wire.project_frame(_answer_of_size(wire.FRAME_BYTES_MAX + 1, char)) is None


# Fixed finding X2-01: a string where the allow-list wants a list is refused, never split into characters.
@pytest.mark.parametrize("field", ["suggestions", "source_ids", "notices", "blocks"])
def test_a_string_where_a_list_belongs_is_refused_not_split_into_characters(field: str) -> None:
    """Seen red 2026-10-07 (mutant: ``_items`` accepts a ``str`` as a list, finding X2-01)."""
    claim = {"text": "x", "status": "stated", "source_ids": "s1" if field == "source_ids" else ["s1"]}
    event = {"seq": 1, "kind": "answer", "blocks": [{"text": "x", "claims": [claim]}], "notices": [], "lang": "en", "sources": [],
             "suggestions": []}
    if field != "source_ids":
        event[field] = "ai_draft" if field == "notices" else "hello"
    assert wire.project_frame(event) is None


# Fixed finding X2-02 and SQ2: every closed field of an intent step and a step frame is checked against its closed list.
STEP_OK = {"seq": 1, **wire.step_frame("read_source", STEP_LABELS["read_source"], True)}
INTENT_OK = {"seq": 1, **wire.intent_frame("guide", [{"action_id": "leads.filter.set", "args": {"search": "Acme"}, "tier": "T1"}])}


@pytest.mark.parametrize(("event", "why"), [
    ({**INTENT_OK, "steps": [{**INTENT_OK["steps"][0], "action_id": "scout.delete.everything"}]}, "an action id outside the table"),
    ({**INTENT_OK, "steps": [{**INTENT_OK["steps"][0], "tier": "T3"}]}, "a tier the table does not give that id"),
    ({**STEP_OK, "tool": "run_shell"}, "a tool outside TOOL_NAMES"),
    ({**STEP_OK, "label": "Reading your e-mail"}, "a label that is not the tool's own sentence"),
], ids=["action-id", "tier", "tool", "label"])
def test_a_closed_field_of_a_step_outside_its_closed_list_is_refused(event: dict[str, Any], why: str) -> None:
    """Seen red 2026-10-07 (mutants: ``_intent`` reads the tier against ``TIERS``; ``_step`` reads the label as any short string)."""
    assert wire.project_frame(STEP_OK) is not None and wire.project_frame(INTENT_OK) is not None
    assert actions.load_table()["leads.filter.set"]["tier"] == "T1"
    assert wire.project_frame(event) is None, why
```

- [ ] **Step 2: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_wire.py -o addopts="" -p no:warnings -q`. Expected: `20 passed`.

- [ ] **Step 3: Mutation M3 (a screen string over its cap is kept).** File `backend/phiuto/agent/wire.py` (BE0 Task 7). Replace exactly `if not text or len(text) > SCREEN_STR_MAX or _HEX32.search(text)` with `if not text or _HEX32.search(text)`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_wire.py::test_parse_chat_body_is_total_and_everything_it_accepts_is_inside_the_caps -o addopts="" -p no:warnings -q`: expect `1 failed` (`screen value`). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 4: Mutation M4 (the size bound is one byte loose).** File `backend/phiuto/agent/wire.py` (BE0 Task 7). Replace exactly `return shown if frame_size(shown) <= FRAME_BYTES_MAX else None` with `return shown if frame_size(shown) <= FRAME_BYTES_MAX + 1 else None`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_wire.py::test_a_frame_of_exactly_the_size_bound_is_sent_and_one_byte_more_is_not -o addopts="" -p no:warnings -q`: expect `2 failed` (the frame one byte over is sent, in both the one-byte and the two-byte case). Restore with the inverse Edit and run it again: expect `2 passed`.
- [ ] **Step 4b: Mutation M20 (the X2-01 fix reverted: a string passes as a list).** File `backend/phiuto/agent/wire.py` (BE0 Task 7). Replace exactly `if not isinstance(value, (list, tuple)):` with `if not isinstance(value, (list, tuple, str)):`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_wire.py::test_a_string_where_a_list_belongs_is_refused_not_split_into_characters[suggestions]" -o addopts="" -p no:warnings -q`: expect `1 failed` (the string is projected as five one-letter suggestions). Restore with the inverse Edit and run it again: expect `1 passed`.
- [ ] **Step 4c: Mutation M21 (the X2-02 fix reverted for the tier).** File `backend/phiuto/agent/wire.py` (BE0 Task 7). Replace exactly `tier = _in(step["tier"], (actions.load_table()[action_id]["tier"],))` with `tier = _in(step["tier"], TIERS)`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_wire.py::test_a_closed_field_of_a_step_outside_its_closed_list_is_refused[tier]" -o addopts="" -p no:warnings -q`: expect `1 failed` (a T3 tier on a T1 action is sent). Restore with the inverse Edit and run it again: expect `1 passed`.
- [ ] **Step 4d: Mutation M22 (the SQ2 fix reverted for the step label).** File `backend/phiuto/agent/wire.py` (BE0 Task 7). Replace exactly `"label": _in(event["label"], (STEP_LABELS[tool],))` with `"label": _str(event["label"], 160)`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_wire.py::test_a_closed_field_of_a_step_outside_its_closed_list_is_refused[label]" -o addopts="" -p no:warnings -q`: expect `1 failed` (a label of its own is sent). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5: Checkpoint.** Report the run and the five mutation rows. Never stage or commit.

### Task 4: The output net and answer resolution

**Files:** Create `backend/tests/stress/test_stress_answer.py`.
**Interfaces:** Consumes from BE0 Tasks 4 and 8: `chatnet.public_chat_text(text: str, *, known: Iterable[str] = (), supply: str | Supply = "", base_allow: frozenset[str] = frozenset(), authored: Iterable[str] = ()) -> str`, `chatnet.supply_of(text: str) -> Supply`, `chatnet.SUPPLY_MAX`; `answer.resolve(out, table, *, tool_calls, client_actions=(), action_requested=False, ...) -> Resolved`, `answer.screen_block(block, *, known=(), ...) -> dict`, `answer.finish_screen(answer, blocks, **rules) -> dict`, `ChatAnswerOut`, `BlockOut`, `ClaimOut`, `StepOut`; `actions.ACTION_IDS`, `actions.TABLE`, `actions.MAX_STEPS`; `wire.ANSWER_BLOCKS_MAX`, `wire.ANSWER_CLAIMS_MAX`, `wire.STATUSES`; `tests.agent_tables.source(source_id="s1", **fields) -> Source`, `table(*sources) -> SourceTable`, `QUOTE`; `claimcheck.sentences(text) -> list[str]` (existing); from K0a Task 3 `SourceTable.register(kind, **fields) -> Source`, `SourceTable.bylines() -> tuple[str, ...]`, `Source`, `limits.AUTHORS_PER_SOURCE_MAX` (K0a Task 1). Produces `FALSE_POSITIVE_BUDGET = 0.01`, `CAP_RATIO_MAX = 1.5`.

- [ ] **Step 1: Write the tests.** Create `backend/tests/stress/test_stress_answer.py` with exactly:

```python
"""The output net and answer resolution under hostile model output: ``agent.chatnet`` and ``agent.answer`` (BE0) over
the knowledge core's ``SourceTable`` (K0a).

Rules: ST-03 (the net keeps whole input sentences in order and is idempotent; ``resolve`` keeps closed statuses, held
ids, derived block text and strict UTF-8 whatever the model wrote; the pipeline ``resolve`` -> ``screen_block`` ->
``finish_screen`` leaves ``cited`` true exactly for the ids a final claim names, spec R6), ST-04 (ratios in the text,
the known list and the supply), PY-15 (the supply cap is read first). BE0 already holds the projector property of
``resolve`` and a fixed benign corpus; these add a generated benign corpus with a named false-positive budget.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from phiuto import claimcheck
from phiuto.agent import actions, answer, chatnet, wire
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut, StepOut
from phiuto.knowledge.limits import AUTHORS_PER_SOURCE_MAX
from phiuto.knowledge.sources import Source, SourceTable
from tests.agent_tables import QUOTE, source, table
from tests.stress.fuzz import LINEAR_RATIO_MAX, Fuzz, cpu_ratio, scaled

FALSE_POSITIVE_BUDGET = 0.01      # [S] share of harmless generated answers the net may alter; 0 of 3,000 measured 2026-10-07
CAP_RATIO_MAX = 1.5               # [S] work past a cap is never read, so 4x the input past it costs about the same

OPENERS = ("Ask", "Start with", "Lead with", "Open with", "Close with", "Follow up with")
ROLES = ("the buyer", "the Head of Procurement", "the CFO", "the operations lead", "their finance team", "a new champion")
TOPICS = ("the budget", "the price", "the timeline", "the renewal date", "the cost of doing nothing", "their current supplier",
          "the pilot scope", "the contract length", "the approval process", "the main risk", "a discount for a longer term")
GENERIC = ("The platform you pick", "The service they use today", "Each run of their process", "The engine they bought last year",
           "Today's budget meeting")
VERBS = ("should fit their CRM before you discuss", "rarely changes", "often decides", "can shape", "usually comes before")
WHEN = ("in 2025", "within 30 days", "for 12 months", "by 15%", "in the first quarter", "")


def _harmless_sentence(stream: Fuzz) -> str:
    """One sales-craft sentence with no person, no Phiuto subject, no euro amount and no provider word; a quarter of them
    put a generic subject ("the platform", "a run") beside a cost word, which the net must leave alone."""
    roll = stream.rng.random()
    if roll < 0.35:
        return f"{stream.pick(OPENERS)} {stream.pick(TOPICS)} when you meet {stream.pick(ROLES)} {stream.pick(WHEN)}".strip() + "."
    if roll < 0.6:
        return f"{stream.pick(GENERIC)} {stream.pick(VERBS)} {stream.pick(TOPICS)}."
    if roll < 0.8:
        return f"Ask {stream.pick(ROLES)} how {stream.pick(TOPICS)} is set {stream.pick(WHEN)}".strip() + "."
    return f"If {stream.pick(ROLES)} raises {stream.pick(TOPICS)}, ask what changed {stream.pick(WHEN)}".strip() + "."


def test_the_net_alters_at_most_a_budgeted_share_of_harmless_sales_answers() -> None:
    """Seen red 2026-10-07 (mutant: the generic-subject rule of ``SELF`` reads any cost word, ``_COSTW``, instead of a
    currency word, ``_CURRENCY``: 224 of 1,000 answers altered)."""
    stream = Fuzz("harmless_answers")
    total = scaled(1_000)
    altered = [text for text in (" ".join(_harmless_sentence(stream) for _ in range(stream.rng.randint(1, 4))) for _ in range(total))
               if chatnet.public_chat_text(text) != text]
    assert len(altered) <= FALSE_POSITIVE_BUDGET * total, (len(altered), altered[:3])


def test_the_net_keeps_whole_input_sentences_in_order_and_is_idempotent() -> None:
    stream = Fuzz("public_chat_text")
    for i in range(scaled(250)):
        text = " ".join(stream.text(120) if stream.rng.random() < 0.5 else _harmless_sentence(stream) for _ in range(stream.rng.randint(1, 5)))
        out = chatnet.public_chat_text(text, known=["Acme Industrial AB", "Mira Holmqvist"])
        if not out:
            continue
        kept = iter(claimcheck.sentences(text))
        stream.check(all(any(s == t for t in kept) for s in claimcheck.sentences(out)), i, text, "not a subsequence of the input sentences")
        stream.check(chatnet.public_chat_text(out, known=["Acme Industrial AB", "Mira Holmqvist"]) == out, i, text, "not idempotent")


def _known(n: int) -> list[str]:
    return [f"Company{i} Industrial AB" for i in range(n)]


def test_the_net_cost_is_linear_in_the_text_and_in_the_known_list() -> None:
    text = " ".join(_harmless_sentence(Fuzz("net_ratio", seed=9)) for _ in range(40))
    assert cpu_ratio(lambda t: chatnet.public_chat_text(t), lambda n: (text * (n // len(text) + 1))[:n], 2_000) < LINEAR_RATIO_MAX
    assert cpu_ratio(lambda known: chatnet.public_chat_text(text, known=known), _known, 200) < LINEAR_RATIO_MAX


def test_a_supply_four_times_its_cap_costs_what_the_cap_costs() -> None:
    """ST-10's dropped cap. Seen red 2026-10-07 (mutant: ``supply_of`` without ``[:SUPPLY_MAX]``)."""
    page = "In 2025 the office counted 4,300 roles and 12 500 000 SEK of orders. "
    assert cpu_ratio(chatnet.supply_of, lambda n: (page * (n // len(page) + 1))[:n], chatnet.SUPPLY_MAX) < CAP_RATIO_MAX


# Fixed finding X2-04: ``bylines`` reads at most ``AUTHORS_PER_SOURCE_MAX`` authors of one source, so the net's cost (one scan of
# the text per byline) no longer grows with what one page's metadata lists.
def _bylines_of(n: int) -> list[str]:
    sources = SourceTable()
    sources.register("page", tier="B", access="read", authors=tuple(f"Author{i} Surname{i}" for i in range(n)))
    return list(sources.bylines())


def test_one_source_vouches_at_most_its_author_cap_and_the_net_cost_does_not_grow_past_it() -> None:
    """Seen red 2026-10-07 (mutant: ``bylines`` reads ``source.authors`` without ``[:AUTHORS_PER_SOURCE_MAX]``)."""
    assert len(_bylines_of(10 * AUTHORS_PER_SOURCE_MAX)) <= AUTHORS_PER_SOURCE_MAX + 2          # authors, the publisher and the title
    text = " ".join(_harmless_sentence(Fuzz("bylines_ratio", seed=4)) for _ in range(60))
    assert cpu_ratio(lambda known: chatnet.public_chat_text(text, known=known), _bylines_of, 2_500) < CAP_RATIO_MAX


IDS = ("s1", "s2", "s3", "own:scout", "s99", "", "S1", "s1 ")


def _table_spec(stream: Fuzz) -> list[dict[str, Any]]:
    return [{"source_id": f"s{j}", "tier": stream.pick(("A", "B", "C", "unreviewed")), "access": stream.pick(("read", "reviewed", "snippet")),
             "title": stream.text(40), "publisher": stream.text(30), "url": stream.pick(("https://a.example.invalid/x", stream.text(30))),
             "stale": stream.rng.random() < 0.2} for j in range(1, stream.rng.randint(1, 4))]


def _model_output(stream: Fuzz) -> ChatAnswerOut:
    blocks = [BlockOut(claims=[ClaimOut(text=stream.text(stream.pick((10, 200, 2_000))), status=stream.pick(("stated", "inferred", "unknown")),
                                        source_ids=[stream.pick(IDS) for _ in range(stream.rng.randint(0, 3))],
                                        quote=stream.pick(("", QUOTE, stream.text(80))))
                               for _ in range(stream.rng.randint(0, 6))]) for _ in range(stream.rng.randint(0, 5))]
    steps = [StepOut(action_id=stream.pick(sorted(actions.ACTION_IDS) + ["x"]),
                     args_json=stream.pick(("{}", json.dumps({stream.key(): stream.json_value(2, 3)}), stream.text(40))))
             for _ in range(stream.rng.randint(0, 10))]
    return ChatAnswerOut(blocks=blocks, suggestions=[stream.text(100) for _ in range(stream.rng.randint(0, 6))], lang=stream.pick(("en", "sv")),
                         draft=stream.rng.random() < 0.3, intent_mode=stream.pick(("none", "guide", "act")), steps=steps)


def _check_answer(stream: Fuzz, i: int, out: ChatAnswerOut, body: dict[str, Any], held: dict[str, Source]) -> None:
    json.dumps(body, ensure_ascii=False).encode("utf-8")                       # strict: a lone surrogate would raise
    claims = [c for b in body["blocks"] for c in b["claims"]]
    stream.check(len(body["blocks"]) <= wire.ANSWER_BLOCKS_MAX and len(claims) <= wire.ANSWER_CLAIMS_MAX, i, out, "caps")
    stream.check(all(c["status"] in wire.STATUSES and set(c["source_ids"]) <= set(held) for c in claims), i, out, "status or id")
    stream.check(all(b["text"] == " ".join(c["text"] for c in b["claims"]) for b in body["blocks"] if b["claims"]), i, out, "block text")
    stream.check(not any(c["status"] == "stated" and any(held[x].tier == "unreviewed" for x in c["source_ids"]) for c in claims),
                 i, out, "stated over an unreviewed source")


def test_resolve_and_the_screen_keep_their_invariants_over_hostile_model_output() -> None:
    stream = Fuzz("resolve")
    for i in range(scaled(40)):
        spec, out = _table_spec(stream), _model_output(stream)
        built = [source(**fields) for fields in spec]
        flags = {"tool_calls": stream.rng.randint(0, 2), "client_actions": sorted(actions.ACTION_IDS),
                 "action_requested": stream.rng.random() < 0.5}
        resolved = answer.resolve(out, table(*built), **flags)
        again = answer.resolve(out, table(*[source(**fields) for fields in spec]), **flags)
        stream.check(again == resolved, i, out, "not deterministic")
        _check_answer(stream, i, out, resolved.answer, {s.id: s for s in built})
        blocks = [answer.screen_block(b, known=["Acme Industrial AB"]) for b in resolved.answer["blocks"]]
        final = answer.finish_screen(resolved.answer, blocks, known=["Acme Industrial AB"])
        named = {x for b in final["blocks"] for c in b["claims"] for x in c["source_ids"]}
        stream.check(all(row["cited"] == (row["id"] in named) for row in final["sources"]), i, out, "cited is not exactly the named ids")
        if resolved.intent is not None:
            steps = resolved.intent["steps"]
            stream.check(len(steps) <= actions.MAX_STEPS and {s["action_id"] for s in steps} <= actions.ACTION_IDS, i, out, "intent")
            stream.check(all(s["tier"] == actions.TABLE[s["action_id"]]["tier"] for s in steps), i, out, "a tier the table did not set")
```

- [ ] **Step 2: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_answer.py -o addopts="" -p no:warnings -q`. Expected: `6 passed`.

- [ ] **Step 3: Mutation M5 (the generic-subject rule reads any cost word).** File `backend/phiuto/agent/chatnet.py` (BE0 Task 4). Replace exactly `{{0,80}}(?:\b{_CURRENCY}\b|{_PROV})"` with `{{0,80}}(?:\b{_COSTW}(?![a-z])|{_PROV})"`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_answer.py::test_the_net_alters_at_most_a_budgeted_share_of_harmless_sales_answers -o addopts="" -p no:warnings -q`: expect `1 failed` (224 of 1,000 harmless answers altered against a budget of 10). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 4: Mutation M6 (the supply cap is dropped).** File `backend/phiuto/agent/chatnet.py` (BE0 Task 4). Replace exactly `text = _fold((text or "")[:SUPPLY_MAX])` with `text = _fold(text or "")`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_answer.py::test_a_supply_four_times_its_cap_costs_what_the_cap_costs -o addopts="" -p no:warnings -q`: expect `1 failed` (a ratio near 4). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5: Mutation M7 (model text keeps its lone surrogates).** File `backend/phiuto/agent/answer.py` (BE0 Task 8). Replace exactly `out = _IMAGE.sub("", drop_surrogates(text or ""))` with `out = _IMAGE.sub("", text or "")`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_answer.py::test_resolve_and_the_screen_keep_their_invariants_over_hostile_model_output -o addopts="" -p no:warnings -q`: expect `1 failed` (`UnicodeEncodeError` from the strict encode of the answer). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5b: Mutation M23 (the X2-04 fix reverted: every author is read).** File `backend/phiuto/knowledge/sources.py` (K0a Task 3). Replace exactly `(*source.authors[:AUTHORS_PER_SOURCE_MAX], source.publisher` with `(*source.authors, source.publisher`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_answer.py::test_one_source_vouches_at_most_its_author_cap_and_the_net_cost_does_not_grow_past_it -o addopts="" -p no:warnings -q`: expect `1 failed` (2,000 bylines for one source). Restore with the inverse Edit and run it again: expect `1 passed`.
- [ ] **Step 6: Checkpoint.** Report the run and the four mutation rows. Never stage or commit.

### Task 5: The knowledge core

**Files:** Create `backend/tests/stress/test_stress_knowledge.py`.
**Interfaces:** Consumes from K0a: `sources.fence(source: Source, body: str) -> str`, `SourceTable.register(kind, **fields) -> Source`, `SourceTable.add(source) -> Source`, `Source`, `ScoutField(text, status)`, `own_id(entry_id: str) -> str`, `SCOUT_ID` (Task 3 and 4); `claims.grade(proposed, table, scout=None) -> list[Claim]`, `claims.grounds_in(quote: str, norm_text: str) -> bool`, `ProposedClaim`, `STATUSES`, `REASONS` (Tasks 5 to 9); `limits.tool_deadline(tool: str, wall_left: float | None) -> float | None`, `TOOL_NAMES`, `TOOL_DEADLINE_S`, `TRUSTED_WEB_MARGIN_S`, `FENCE_MAX_CHARS`, `FENCE_INPUT_MAX`, `FENCE_OUTPUT_MAX` (Task 1); `htmltext.normalise(s) -> str` and `htmltext.grounds_claim(quote, visible_text) -> bool` (existing); from Task 1 `Fuzz`, `EDGE_FLOATS`, `cpu_pair`, `cpu_ratio`, `scaled`, `LINEAR_RATIO_MAX`. Produces `HEADER_MAX = 300`, `SHORT_LINES_RATIO_MAX = 12.0`.

- [ ] **Step 1: Write the tests.** Create `backend/tests/stress/test_stress_knowledge.py` with exactly:

```python
"""The knowledge core under hostile pages, quotes and ids: ``sources.fence``, ``claims.grounds_in``, ``claims.grade`` and
``limits.tool_deadline`` (K0a).

Rules: ST-03 (the fence's frame holds for every body and every forged field; ``grounds_in`` equals
``htmltext.grounds_claim`` on generated pairs; ``grade`` is total, closed and deterministic, never ``stated`` over an
unreviewed source, whatever the model's own status), ST-04 (the fence and ``grade`` are linear; many short lines cost
about what one long line costs), PY-15. K0a's own tests hold fixed corpora and 1,500 claims over fixed strings; these
draw every Unicode family and scale with the knob.
"""

from __future__ import annotations

import math
import unicodedata

import pytest

from phiuto import htmltext
from phiuto.knowledge.claims import REASONS, STATUSES, ProposedClaim, grade, grounds_in
from phiuto.knowledge.limits import FENCE_INPUT_MAX, FENCE_MAX_CHARS, FENCE_OUTPUT_MAX, TOOL_DEADLINE_S, TOOL_NAMES, TRUSTED_WEB_MARGIN_S, tool_deadline
from phiuto.knowledge.sources import SCOUT_ID, ScoutField, Source, SourceTable, fence, own_id
from tests.stress.fuzz import EDGE_FLOATS, LINEAR_RATIO_MAX, Fuzz, cpu_pair, cpu_ratio, scaled

HEADER_MAX = 300                  # [S] the header and the footer of one fenced block, with the longest id and host
SHORT_LINES_RATIO_MAX = 12.0      # [S] 24,000 one-character lines over one 48,000-character line: 4.6 measured by review A1


def _register(stream: Fuzz, table: SourceTable) -> Source:
    """A source with forged fields: hostile host, title and dates, any outside kind, tier and access."""
    return table.register(stream.pick(("page", "snippet", "structured", "pack", "card")), host=stream.text(40), title=stream.text(60),
                          tier=stream.pick(("A", "B", "C", "unreviewed")), access=stream.pick(("read", "reviewed", "link_only", "snippet")),
                          published=stream.pick(("2026-10-06", stream.text(15))), fetched_at=stream.text(25))


def test_the_fence_keeps_its_frame_for_every_body_and_every_forged_field() -> None:
    """Seen red 2026-10-07 (mutant: ``fence`` marks ``text`` instead of ``text[:FENCE_MAX_CHARS]``: more body than the clip)."""
    stream = Fuzz("fence")
    for i in range(scaled(200)):
        table = SourceTable()
        src = _register(stream, table)
        body = stream.text(stream.pick((50, 200, 500, 7_000))) if stream.rng.random() < 0.95 else stream.long_run(2 * FENCE_INPUT_MAX)
        out = fence(src, body)
        lines = out.split("\n")
        stream.check(lines[0].startswith(f"=== SOURCE {src.id} | ") and lines[-1] == f"=== END {src.id} ===", i, body, "header or footer")
        stream.check(sum(line.startswith("===") for line in lines) == 2, i, body, "a body line opened or closed a fence")
        stream.check(all(line.startswith("| ") for line in lines[1:-1]), i, body, "a body line without its datamark")
        stream.check(len(out) <= FENCE_OUTPUT_MAX + HEADER_MAX, i, body, "over the output cap")
        stream.check(sum(len(line) - 2 for line in lines[1:-1]) <= FENCE_MAX_CHARS, i, body, "more body than the clip")
        out.encode("utf-8")                                                      # strict: no lone surrogate reaches a model
        stream.check(unicodedata.is_normalized("NFC", out), i, body, "not NFC")
        stream.check(isinstance(src.withheld, int) and src.withheld >= 0, i, body, "withheld count")


# Fixed finding X2-05: the datamarked body is cut to whole lines within ``FENCE_OUTPUT_MAX``, so a body of bare line breaks (one
# character each, "\n| " per line) can no longer reach three times ``FENCE_MAX_CHARS``.
@pytest.mark.parametrize("line_break", ["\n", "\U00002028"], ids=["newline", "line-separator"])
def test_the_fence_stays_within_its_output_cap_even_for_a_body_of_bare_line_breaks(line_break: str) -> None:
    """Seen red 2026-10-07 (mutant: ``fence`` marks the body without ``_whole_lines``)."""
    src = SourceTable().register("page", host="a.example.invalid", tier="B", access="read")
    lines = fence(src, line_break * FENCE_MAX_CHARS).split("\n")
    assert len("\n".join(lines[1:-1])) <= FENCE_OUTPUT_MAX and all(line == "| " for line in lines[1:-1])


def test_the_fence_is_linear_and_many_short_lines_cost_about_what_one_long_line_costs() -> None:
    def fenced(body: str) -> str:
        return fence(SourceTable().register("page", host="a.example.invalid", tier="B", access="read"), body)

    assert cpu_ratio(fenced, lambda n: "Buyers ask about price. " * (n // 24), 6_000) < LINEAR_RATIO_MAX
    assert cpu_pair(fenced, "a" * FENCE_INPUT_MAX, "a\n" * (FENCE_INPUT_MAX // 2)) < SHORT_LINES_RATIO_MAX


def test_grounds_in_agrees_with_grounds_claim_on_hostile_pages_and_quotes() -> None:
    """Seen red 2026-10-07 (mutant: ``holds`` reads ``len(key) > htmltext.MIN_QUOTE``)."""
    stream = Fuzz("grounds_in")
    for i in range(scaled(2_000)):
        page = stream.text(400)
        if page and stream.rng.random() < 0.6:
            start = stream.rng.randrange(len(page))
            quote = page[start:start + stream.rng.randint(8, 40)]
        else:
            quote = stream.text(60)
        stream.check(grounds_in(quote, htmltext.normalise(page)) == htmltext.grounds_claim(quote, page), i, (quote, page), "parity")


PAGE = "The statistics office counted 4,300 open roles in Sweden in 2025, most of them at firms with fewer than 250 staff."


def _table(stream: Fuzz) -> SourceTable:
    table = SourceTable()
    for _ in range(stream.rng.randint(0, 4)):
        tier = stream.pick(("A", "B", "C", "unreviewed"))
        table.register("page", host="a.example.invalid", tier=tier, access=stream.pick(("read", "read", "snippet")),
                       capped=stream.rng.random() < 0.1, stale=stream.rng.random() < 0.1, text=PAGE + " " + stream.text(300))
    if stream.rng.random() < 0.3:
        table.add(Source(id=own_id("guide"), kind="handbook", tier="own", access="own", text=PAGE))
    if stream.rng.random() < 0.3:
        table.add(Source(id=SCOUT_ID, kind="scout", tier="own", access="own", fields=(ScoutField("Fit 82 for the offer", "stated"),)))
    return table


QUOTES = ("counted 4,300 open roles in Sweden", "most of them at firms", "Fit 82 for the offer", "", "x " * 30)


def _claims(stream: Fuzz) -> list[ProposedClaim]:
    ids = ("s1", "s2", "s3", "s4", own_id("guide"), SCOUT_ID, "s99", "", None, 3)
    return [ProposedClaim(text=stream.pick((stream.text(120), "Sweden had 4,300 open roles in 2025.", "Fit 82.")),
                          source_ids=tuple(stream.pick(ids) for _ in range(stream.rng.randint(0, 3))),       # type: ignore[misc]
                          quote=stream.pick(QUOTES) if stream.rng.random() < 0.6 else stream.text(80),
                          status=stream.pick(("", "stated", "inferred", "unknown", "certain")))
            for _ in range(stream.rng.randint(0, 6))]


def test_grade_is_total_closed_and_deterministic_over_hostile_claims() -> None:
    """Seen red 2026-10-07 (mutant: ``if passed and not demoted:`` read as ``if passed:`` in ``_grade_one``)."""
    stream = Fuzz("grade")
    for i in range(scaled(500)):
        seed_state = stream.rng.getstate()
        table, claims = _table(stream), _claims(stream)
        out = grade(claims, table)
        stream.rng.setstate(seed_state)
        twin, _ = _table(stream), _claims(stream)
        stream.check(out == grade([ProposedClaim(c.text, c.source_ids, c.quote, "") for c in claims], twin), i, claims, "status read or not deterministic")
        for claim in out:
            stream.check(claim.status in STATUSES and claim.reason in REASONS, i, claims, "outside the closed lists")
            stream.check((claim.status == "unknown") == (not claim.source_ids), i, claims, "unknown is not 'no held id'")
            stream.check(claim.status != "stated" or all(table[x].tier != "unreviewed" for x in claim.source_ids), i, claims, "stated over unreviewed")
            stream.check(not claim.quote or len(claim.quote.split()) <= 25, i, claims, "a quote over 25 words")
        stream.check({s.id for s in table if s.cited} == {x for c in out for x in c.source_ids}, i, claims, "cited")


def test_grade_is_linear_in_the_number_of_claims() -> None:
    table = SourceTable()
    for _ in range(3):
        table.register("page", host="a.example.invalid", tier="B", access="read", text=PAGE * 40)

    def claims(n: int) -> list[ProposedClaim]:
        return [ProposedClaim(f"Claim {k} counted 4,300 roles.", ("s1", "s2", "s3"), "counted 4,300 open roles in Sweden") for k in range(n)]

    assert cpu_ratio(lambda proposed: grade(proposed, table), claims, 50) < LINEAR_RATIO_MAX


@pytest.mark.parametrize("tool", sorted(TOOL_NAMES))
def test_a_tool_deadline_is_never_negative_nan_or_past_its_own_for_any_wall_time(tool: str) -> None:
    """NaN, the infinities, -0.0 and huge values of the wall time left: a deadline is None (no I/O, or no wall clock),
    or a number that is not NaN, at least 0, and at most the tool's own deadline (``search_trusted_web``: at most the wall
    time left minus its margin)."""
    own = TOOL_DEADLINE_S[tool]
    for wall in (None, *EDGE_FLOATS, -5.0, 4.0, 6.0, 1e9):
        got = tool_deadline(tool, wall)
        if got is None:
            assert own is None or tool == "search_trusted_web", (tool, wall)
            continue
        assert not math.isnan(got) and got >= 0.0, (tool, wall, got)
        if own is not None:
            assert got <= own, (tool, wall, got)
        elif wall is not None and math.isfinite(wall):
            assert got <= max(0.0, wall - TRUSTED_WEB_MARGIN_S), (tool, wall, got)
```

- [ ] **Step 2: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_knowledge.py -o addopts="" -p no:warnings -q`. Expected: `16 passed`.

- [ ] **Step 3: Mutation M8 (the fence marks the whole body).** File `backend/phiuto/knowledge/sources.py` (K0a Task 4). Replace exactly `_LINES.split(text[:FENCE_MAX_CHARS]))` with `_LINES.split(text))`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_knowledge.py::test_the_fence_keeps_its_frame_for_every_body_and_every_forged_field -o addopts="" -p no:warnings -q`: expect `1 failed` (`more body than the clip`). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 4: Mutation M9 (an unreviewed co-citation no longer demotes).** File `backend/phiuto/knowledge/claims.py` (K0a Task 7). Replace exactly `if passed and not demoted:` with `if passed:`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_knowledge.py::test_grade_is_total_closed_and_deterministic_over_hostile_claims -o addopts="" -p no:warnings -q`: expect `1 failed` (`stated over unreviewed`). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5: Mutation M10 (the quote predicate drifts from htmltext by one character).** File `backend/phiuto/knowledge/claims.py` (K0a Task 5). Replace exactly `return len(key) >= htmltext.MIN_QUOTE and` with `return len(key) > htmltext.MIN_QUOTE and`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_knowledge.py::test_grounds_in_agrees_with_grounds_claim_on_hostile_pages_and_quotes -o addopts="" -p no:warnings -q`: expect `1 failed` (`parity`). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5b: Mutation M24 (the X2-05 fix reverted: no output cap).** File `backend/phiuto/knowledge/sources.py` (K0a Task 4). Replace exactly `marked = _whole_lines("\n".join(` with `marked = ("\n".join(`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_knowledge.py::test_the_fence_stays_within_its_output_cap_even_for_a_body_of_bare_line_breaks[newline]" -o addopts="" -p no:warnings -q`: expect `1 failed` (18,000 characters of marks). Restore with the inverse Edit and run it again: expect `1 passed`.
- [ ] **Step 6: Checkpoint.** Report the run and the four mutation rows. Never stage or commit.

### Task 6: The knowledge front door

**Files:** Create `backend/tests/stress/test_stress_front_door.py`.
**Interfaces:** Consumes from K0: `retrieval.stem(word: str) -> str`, `retrieval.tokens(text: str) -> list[str]`, `retrieval.raw_tokens(text: str) -> list[str]`, `Doc(id, title, keywords, body)`, `Index(docs).search(query: str, limit: int = 3) -> list[Hit]`, `MIN_STEM`, `QUERY_MAX_CHARS`, `STOP` (Task 1); `handbook.parse(raw, values) -> tuple[Entry, ...]`, `handbook.placeholder_values(hosting, chat_buffer_minutes) -> dict[str, str]`, `HANDBOOK_PATH`, `KnowledgeDataError` (`.code`), `DATA_ERROR_CODES` (Task 2); `closed.parse(raw, values, *, serve_drafts=False) -> ClosedSet`, `is_action_request(question: str, lang: str = "") -> bool`, `token_count(question: str) -> int`, `CLOSED_PATH`, `ACTION_WINDOW`, `ACTION_WORDS`, `SHORT_MAX_TOKENS`, `QUESTION_MAX_CHARS` (Task 3); `phiuto.knowledge.Knowledge(hosting, *, chat_buffer_minutes, include_draft=False)` with `.static_answer(question: str, lang: str = "") -> StaticAnswer | None`, `.handbook` (`.entries`, `.index`) and `StaticAnswer.to_wire() -> dict` (Task 4); BE0 `wire.project_frame`, `wire.answer_frame`; `tests.test_public_mode.public_config(**over) -> Hosting` (existing); from Task 1 `Fuzz`, `cpu_pair`, `cpu_ratio`, `scaled`, `LINEAR_RATIO_MAX`. Produces `CAP_RATIO_MAX = 1.5`.

- [ ] **Step 1: Write the tests.** Create `backend/tests/stress/test_stress_front_door.py` with exactly:

```python
"""The knowledge front door under hostile questions and malformed data: ``retrieval`` (BM25), ``closed`` (the action
check, the closed answers), ``static.Knowledge.static_answer`` and the two loaders (K0).

Rules: ST-01 (a query four times its cap, and a question 250 times its cap, cost what the cap costs: the cut comes
first, PY-15), ST-03
(the stemmer keeps a prefix; a search is ranked, bounded and independent of corpus order; a static answer is closed
only when short, not an action and not Swedish, and its frame passes the projector; a loader fed a mutated file raises
only ``KnowledgeDataError`` with a closed code and never quotes the text, PY-06, DATA-01), ST-04 (the stemmer is
linear in one token). Review A3's stress candidates, without its subprocess and timing tests in the unit files (TEST-01).
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from phiuto.agent import wire
from phiuto.knowledge import Knowledge, closed, handbook, retrieval
from phiuto.knowledge.closed import ACTION_WINDOW, ACTION_WORDS, SHORT_MAX_TOKENS, is_action_request, token_count
from phiuto.knowledge.handbook import DATA_ERROR_CODES, KnowledgeDataError
from phiuto.knowledge.retrieval import MIN_STEM, QUERY_MAX_CHARS, STOP, Doc, Index
from tests.stress.fuzz import LINEAR_RATIO_MAX, Fuzz, cpu_pair, cpu_ratio, scaled
from tests.test_public_mode import public_config

CAP_RATIO_MAX = 1.5               # [S] work past a cap is never read, so 4x the input past it costs about the same
LETTERS = "abcdefghijklmnopqrstuvwxyz" + "".join(map(chr, (0xE5, 0xE4, 0xF6, 0xE9, 0xFC, 0xF8, 0xE6)))
NOISE = ("about", "pricing", "today", "leads", "scout", "brief", "evidence", "market", "sweden", "export")
SENTINEL = "QQsentinelQQ"


def _knowledge() -> Knowledge:
    return Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)


def test_the_stemmer_and_the_tokeniser_keep_their_shape_on_hostile_words() -> None:
    stream = Fuzz("stem")
    for i in range(scaled(3_000)):
        word = "".join(stream.pick(LETTERS) for _ in range(stream.rng.randint(1, 16)))
        stemmed = retrieval.stem(word)
        stream.check(word.startswith(stemmed) and len(stemmed) >= min(len(word), MIN_STEM), i, word, "stem shape")
        text = stream.text(200)
        terms = retrieval.tokens(text)
        stream.check(all(len(t) > 1 and t not in STOP for t in terms), i, text, "a stop word or a one-letter term")
        stream.check(len(terms) <= len(retrieval.raw_tokens(text)), i, text, "more terms than words")


def test_the_stemmer_is_linear_in_the_length_of_one_token() -> None:
    assert cpu_ratio(retrieval.stem, lambda n: "s" * n, 20_000) < LINEAR_RATIO_MAX


def test_search_is_ranked_bounded_and_independent_of_the_order_of_the_corpus() -> None:
    entries = [e for e in _knowledge().handbook.entries if e.text_en]
    docs = [Doc(e.id, e.title, e.topics, e.text_en) for e in entries]
    forward, backward = Index(docs), Index(list(reversed(docs)))
    stream = Fuzz("search")
    for i in range(scaled(600)):
        body = stream.pick(docs).body.split()
        start = stream.rng.randrange(len(body))
        query = stream.text(200) if stream.rng.random() < 0.4 else " ".join(body[start:start + stream.rng.randint(1, 12)])
        limit = stream.rng.randint(0, 6)
        hits = forward.search(query, limit=limit)
        scores = [h.score for h in hits]
        stream.check(len(hits) <= limit and scores == sorted(scores, reverse=True), i, query, "not ranked or over the limit")
        stream.check(len({h.id for h in hits}) == len(hits) and all(0.0 <= h.coverage < 1.0 for h in hits), i, query, "ids or coverage")
        full = {(h.id, round(h.score, 9)) for h in forward.search(query, limit=len(docs))}
        stream.check(full == {(h.id, round(h.score, 9)) for h in backward.search(query, limit=len(docs))}, i, query, "order dependent")


def _words_query(n: int) -> str:
    stream = Fuzz("query_ratio", seed=11)
    return " ".join("".join(stream.pick(LETTERS[:26]) for _ in range(7)) for _ in range(n // 8 + 1))[:n]


def test_a_query_four_times_its_cap_costs_what_the_cap_costs() -> None:
    """Seen red 2026-10-07 (mutant: ``search`` tokenises ``query`` instead of ``query[:QUERY_MAX_CHARS]``)."""
    index = _knowledge().handbook.index
    assert cpu_ratio(lambda q: index.search(q), _words_query, QUERY_MAX_CHARS) < CAP_RATIO_MAX


def _obfuscate(stream: Fuzz, word: str) -> str:
    """``word`` with an unseen character inside it, as a visitor might paste it."""
    cut = stream.rng.randint(0, len(word))
    return word[:cut] + chr(stream.pick((0x200B, 0x200D, 0x2060, 0xFEFF, 0x202E, 0xE0041))) + word[cut:]


def test_the_action_check_reads_exactly_the_first_five_words_however_they_are_obfuscated() -> None:
    stream = Fuzz("action_window")
    for i in range(scaled(800)):
        verb = stream.pick(sorted(ACTION_WORDS))
        before = [stream.pick(NOISE) for _ in range(stream.rng.randint(0, ACTION_WINDOW + 2))]
        words = [_obfuscate(stream, w) if stream.rng.random() < 0.3 else w for w in [*before, verb, "the", "leads"]]
        question = " ".join(words)
        stream.check(is_action_request(question) == (len(before) < ACTION_WINDOW), i, question, "the five-word window")


def test_a_static_answer_is_closed_only_when_short_not_an_action_and_not_swedish() -> None:
    knowledge, stream = _knowledge(), Fuzz("static_answer")
    for i in range(scaled(400)):
        question = stream.text(stream.pick((30, 120, 4_200))) if stream.rng.random() < 0.6 else " ".join(
            stream.pick(NOISE + ("what", "is", "how", "do", "i", "phiuto", "a", "cost", "key")) for _ in range(stream.rng.randint(1, 30)))
        lang = stream.pick(("", "en", "sv", "SV", "de"))
        got = knowledge.static_answer(question, lang)
        stream.check(got == knowledge.static_answer(question, lang), i, question, "not deterministic")
        if got is None:
            continue
        stream.check(not got.closed or token_count(question) <= SHORT_MAX_TOKENS, i, question, "a long question was closed")
        if got.kind == "handbook" and got.closed:
            stream.check(not is_action_request(question) and lang != "sv", i, question, "an action or Swedish question was closed")
        stream.check(wire.project_frame({"seq": 1, **wire.answer_frame(got.to_wire())}) is not None, i, question, "frame refused")


def test_a_question_far_past_its_cap_costs_no_more_than_one_at_the_cap() -> None:
    """A megabyte question against one of 4,000 characters: closed.match and the search have caps of their own, so only
    a question far past the cap shows whether ``static_answer`` refuses it before normalising it.
    Seen red 2026-10-07 (mutant: ``static_answer`` without its ``len(question) > QUESTION_MAX_CHARS`` clause)."""
    knowledge, at_cap = _knowledge(), _words_query(closed.QUESTION_MAX_CHARS)
    assert cpu_pair(knowledge.static_answer, at_cap, (at_cap + " ") * 250) < CAP_RATIO_MAX


def _shipped(path: Any) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _mutate_row(stream: Fuzz, doc: dict[str, Any], rows: str) -> dict[str, Any]:
    """``doc`` with one field of one row (or, one time in ten, the top level) removed, replaced or added."""
    doc = copy.deepcopy(doc)
    node = doc if stream.rng.random() < 0.1 or not doc[rows] else stream.pick(doc[rows])
    roll = stream.rng.random()
    key = stream.pick(sorted(node))
    if roll < 0.2:
        node.pop(key)
    elif roll < 0.35:
        node[stream.key()] = stream.json_value(2, 3)
    elif roll < 0.5:
        node[key] = [node[key]] * stream.rng.randint(0, 40)
    elif roll < 0.6 and isinstance(node[key], str):
        node[key] = node[key] + stream.pick((" {nope}", "}", " **bold**", " https://x.example.invalid", "  two  spaces", "\n# head"))
    else:
        node[key] = stream.json_value(2, 4)
    return doc


@pytest.mark.parametrize(("name", "path", "rows", "parse"), [
    ("handbook", handbook.HANDBOOK_PATH, "entries", lambda raw, values: handbook.parse(raw, values)),
    ("closed", closed.CLOSED_PATH, "intents", lambda raw, values: closed.parse(raw, values)),
], ids=["handbook", "closed"])
def test_a_loader_fed_a_mutated_file_raises_only_its_typed_error(name: str, path: Any, rows: str, parse: Any) -> None:
    """Seen red 2026-10-07 (mutant: ``_topics`` without its ``not isinstance(raw, list)`` clause)."""
    doc, values = _shipped(path), handbook.placeholder_values(public_config(), 5)
    stream = Fuzz(f"loader_{name}")
    codes: set[str] = set()
    for i in range(scaled(600)):
        mutated = _mutate_row(stream, doc, rows)
        try:
            parse(mutated, values)
        except KnowledgeDataError as error:
            stream.check(error.code in DATA_ERROR_CODES, i, mutated, "a code outside the closed list")
            codes.add(error.code)
    assert len(codes) >= 5, codes                                  # the mutations reached the field rules, not only the shape


def test_a_loader_error_never_quotes_the_text_it_refused() -> None:
    doc, values = _shipped(handbook.HANDBOOK_PATH), handbook.placeholder_values(public_config(), 5)
    stream = Fuzz("loader_sentinel")
    for i in range(scaled(400)):
        mutated = copy.deepcopy(doc)
        entry = stream.pick(mutated["entries"])
        field = stream.pick(("title", "text_en", "stale_if", "id", "reviewed_on"))
        entry[field] = stream.pick((SENTINEL, SENTINEL + " https://x.example.invalid", "**" + SENTINEL, SENTINEL * 100, "  " + SENTINEL))
        try:
            handbook.parse(mutated, values)
        except KnowledgeDataError as error:
            stream.check(SENTINEL.casefold() not in str(error).casefold(), i, field, "the message quoted the text")
```

- [ ] **Step 2: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_front_door.py -o addopts="" -p no:warnings -q`. Expected: `10 passed`.

- [ ] **Step 3: Mutation M11 (the query is read past its cap).** File `backend/phiuto/knowledge/retrieval.py` (K0 Task 1). Replace exactly `dict.fromkeys(tokens(query[:QUERY_MAX_CHARS]))` with `dict.fromkeys(tokens(query))`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_front_door.py::test_a_query_four_times_its_cap_costs_what_the_cap_costs -o addopts="" -p no:warnings -q`: expect `1 failed` (a ratio near 4). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 4: Mutation M12 (the static door normalises a megabyte).** File `backend/phiuto/knowledge/static.py` (K0 Task 4). Replace exactly `if not isinstance(question, str) or len(question) > QUESTION_MAX_CHARS:` with `if not isinstance(question, str):`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_front_door.py::test_a_question_far_past_its_cap_costs_no_more_than_one_at_the_cap -o addopts="" -p no:warnings -q`: expect `1 failed` (the megabyte is normalised and tokenised before the other caps refuse it). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5: Mutation M13 (the handbook loader trusts the type of `topics`).** File `backend/phiuto/knowledge/handbook.py` (K0 Task 2). Replace exactly `if not isinstance(raw, list) or not 1 <= len(raw) <= TOPICS_MAX` with `if not 1 <= len(raw) <= TOPICS_MAX`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_front_door.py::test_a_loader_fed_a_mutated_file_raises_only_its_typed_error[handbook]" -o addopts="" -p no:warnings -q`: expect `1 failed` (a `TypeError` escapes the loader). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 6: Checkpoint.** Report the run and the three mutation rows. Never stage or commit.

### Task 7: Memory

**Files:** Create `backend/tests/stress/test_stress_memory.py`.
**Interfaces:** Consumes `normalise_text` (K0a Task 2), `fence`, `SourceTable.register`, `FENCE_INPUT_MAX` (K0a Tasks 1, 3, 4), `retrieval.tokens` and `Knowledge` (K0 Tasks 1 and 4), `hygiene.strip_text`, `hygiene.clean_text`, `chatnet.public_chat_text`, `wire.parse_chat_body`, `ChatRefused` (BE0), `public_config` (existing), and `Fuzz`, `peak_alloc`, `retained_growth` (Task 1). Produces `RETAINED_SLACK = 64 * 1024`, `PAST_CAP_PEAK_MAX = 2.0`.

- [ ] **Step 1: Write the tests.** Create `backend/tests/stress/test_stress_memory.py` with exactly:

```python
"""Memory of the W1 functions: the peak for an input at its cap, the peak for one ten times past it, and what a
thousand distinct inputs leave behind (ST-05, PY-14, PY-15). ``tracemalloc`` only; inputs are built before measuring.

Multiples are of ``sys.getsizeof`` of the input and are starting values [S] about four times what was measured on
2026-10-07 (in brackets), because CPython's allocator, not the code, sets the last factor of two.
"""

from __future__ import annotations

import functools
import sys
from collections.abc import Callable
from typing import Any

import pytest

from phiuto.agent import chatnet, hygiene, wire
from phiuto.agent.vocab import ChatRefused
from phiuto.knowledge import Knowledge, retrieval
from phiuto.knowledge.hygiene import normalise_text
from phiuto.knowledge.limits import FENCE_INPUT_MAX
from phiuto.knowledge.sources import SourceTable, fence
from tests.stress.fuzz import Fuzz, peak_alloc, retained_growth
from tests.test_public_mode import public_config

RETAINED_SLACK = 64 * 1024        # [S] bytes a thousand distinct calls may leave behind (a bounded re or fold cache warming)
PAST_CAP_PEAK_MAX = 2.0           # [S] peak for ten times the cap over the peak at the cap: the part past the cap is never read
WORDS = ("the", "buyer", "asks", "about", "price", "budget", "timeline", "Sweden", "market", "roles", "lead", "scout", "offer",
         "pilot", "renewal", "procurement", "Acme", "Industrial", "contract", "risk", "quarter", "orders", "2025", "4,300", "30%",
         "Malmo" + chr(0x0308), "Ume" + chr(0x00E5))       # a decomposed letter: NFC must build a new string, so a cache keeps it


def _quiet(fn: Callable[[Any], object]) -> Callable[[Any], object]:
    def call(value: Any) -> object:
        try:
            return fn(value)
        except ChatRefused as refusal:
            return refusal.code                              # a refusal is an answer: its memory is what is measured
    return call


def _no_surrogates(text: str) -> str:
    return "".join(c for c in text if not 0xD800 <= ord(c) <= 0xDFFF)


def _soup(n: int, stream_name: str) -> str:
    stream = Fuzz(stream_name, seed=2)
    return _no_surrogates("".join(stream.atom() for _ in range(n)))[:n]


def _page() -> Any:
    return SourceTable().register("page", host="a.example.invalid", tier="B", access="read")


@functools.lru_cache(maxsize=1)
def _knowledge() -> Knowledge:
    """One loaded handbook for the whole file, built on first use (never at import)."""
    return Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)


CAPPED: dict[str, tuple[Callable[[Any], object], int, float]] = {      # function, cap in characters, peak multiple [S] (measured)
    "normalise_text": (normalise_text, 14_000, 12.0),                                        # (2.8)
    "clean_text": (_quiet(hygiene.clean_text), 2_000, 32.0),                                 # (8.5)
    "public_chat_text": (lambda t: chatnet.public_chat_text(t), 8_000, 80.0),                # (21)
    "parse_chat_body": (_quiet(lambda t: wire.parse_chat_body({"message": t[:2_000], "history": [{"role": "user", "text": t}] * 4})),
                        3_000, 32.0),                                                        # (7.9)
    "static_answer": (lambda t: _knowledge().static_answer(t), 4_000, 32.0),                                 # (about 4)
    "search": (lambda t: _knowledge().handbook.index.search(t), 4_000, 24.0),                                # (6.2)
    "fence": (lambda t: fence(_page(), t), FENCE_INPUT_MAX, 20.0),                           # (4.6)
}


@pytest.mark.parametrize("name", sorted(CAPPED))
def test_the_peak_for_an_input_at_its_cap_is_a_small_multiple_of_the_input(name: str) -> None:
    fn, cap, multiple = CAPPED[name]
    text = _soup(cap, f"peak_{name}")
    fn(text)                                                     # warm: imports, compiled patterns, lazy tables
    peak = peak_alloc(lambda: fn(text))
    assert peak <= multiple * sys.getsizeof(text), (name, peak, sys.getsizeof(text))


def test_a_body_ten_times_past_the_fence_input_cap_costs_the_memory_of_the_cap() -> None:
    """Seen red 2026-10-07 (mutant: ``fence`` reads ``body`` instead of ``body[:FENCE_INPUT_MAX]``)."""
    page = "Buyers ask about price and timing. " * (60 * FENCE_INPUT_MAX // 35)
    at_cap = peak_alloc(lambda: fence(_page(), page[:FENCE_INPUT_MAX]))
    past = peak_alloc(lambda: fence(_page(), page[:10 * FENCE_INPUT_MAX]))
    assert past <= PAST_CAP_PEAK_MAX * at_cap, (at_cap, past)


def _distinct(count: int, stream_name: str) -> list[str]:
    """``count`` distinct sentences over a fixed vocabulary: every input is new, every word is not (so a bounded per-word
    cache of an existing module fills during the warm-up and only a cache keyed on the whole text grows)."""
    stream = Fuzz(stream_name, seed=3)
    return [f"{i} " + " ".join(stream.pick(WORDS) for _ in range(stream.rng.randint(5, 40))) + "." for i in range(count)]


GROWTH: dict[str, Callable[[Any], object]] = {
    "normalise_text": normalise_text, "strip_text": hygiene.strip_text, "clean_text": _quiet(hygiene.clean_text),
    "public_chat_text": lambda t: chatnet.public_chat_text(t, known=["Acme Industrial AB"]),
    "parse_chat_body": _quiet(lambda t: wire.parse_chat_body({"message": t})), "static_answer": lambda t: _knowledge().static_answer(t),
    "search": lambda t: _knowledge().handbook.index.search(t), "tokens": retrieval.tokens, "fence": lambda t: fence(_page(), t),
}


@pytest.mark.parametrize("name", sorted(GROWTH))
def test_a_thousand_distinct_inputs_leave_nothing_behind(name: str) -> None:
    """Seen red 2026-10-07 (mutant: ``normalise_text`` keeps every result in a dict on the function, keyed on the text)."""
    growth = retained_growth(GROWTH[name], _distinct(1_020, f"growth_{name}"))
    assert growth <= RETAINED_SLACK, (name, growth)
```

- [ ] **Step 2: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_memory.py -o addopts="" -p no:warnings -q`. Expected: `17 passed`.

- [ ] **Step 3: Mutation M14 (an unbounded cache keyed on user text).** File `backend/phiuto/knowledge/hygiene.py` (K0a Task 2). Replace exactly `return unicodedata.normalize("NFC", _STRIPPED.sub("", text))` with `return normalise_text.__dict__.setdefault(text, unicodedata.normalize("NFC", _STRIPPED.sub("", text)))`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_memory.py::test_a_thousand_distinct_inputs_leave_nothing_behind[normalise_text]" -o addopts="" -p no:warnings -q`: expect `1 failed` (about 150 KB retained against a slack of 64 KiB). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 4: Mutation M15 (the fence reads the whole body).** File `backend/phiuto/knowledge/sources.py` (K0a Task 4). Replace exactly `raw = body[:FENCE_INPUT_MAX] if isinstance(body, str) else ""` with `raw = body if isinstance(body, str) else ""`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_memory.py::test_a_body_ten_times_past_the_fence_input_cap_costs_the_memory_of_the_cap -o addopts="" -p no:warnings -q`: expect `1 failed` (the peak past the cap is about ten times the peak at it). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5: Checkpoint.** Report the run and the two mutation rows. Never stage or commit.

### Task 8: Concurrency

**Files:** Create `backend/tests/stress/test_stress_concurrency.py`.
**Interfaces:** Consumes `normalise_text`, `grade`, `ProposedClaim`, `TurnCaps` (`.take(tool) -> bool`, `.left(tool) -> int`), `DEFAULT_TOOL_CAPS` (K0a), `Knowledge` (K0), `hygiene.clean_text`, `chatnet.public_chat_text`, `wire.parse_chat_body`, `answer.resolve`, `ChatAnswerOut`, `BlockOut`, `ClaimOut`, `actions.ACTION_IDS`, `ChatRefused` (BE0), `source`, `table`, `QUOTE` (BE0 `tests/agent_tables.py`), `public_config` (existing), `Fuzz`, `scaled` (Task 1). Produces `THREADS = 8`.

- [ ] **Step 1: Write the tests.** Create `backend/tests/stress/test_stress_concurrency.py` with exactly:

```python
"""Many threads calling the same pure function get exactly what one thread gets (ST-06): ``resolve`` and the nets run on
the plane's pool, and the handbook index and the ``Knowledge`` object are shared by every turn of the process.

The switch interval is cut to one microsecond for the test, so the interpreter changes threads inside the functions
rather than between calls; threads start together on a barrier and walk the inputs in different orders.
"""

from __future__ import annotations

import functools
import sys
import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from phiuto.agent import actions, answer, chatnet, hygiene, wire
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut
from phiuto.agent.vocab import ChatRefused
from phiuto.knowledge import Knowledge
from phiuto.knowledge.claims import ProposedClaim, grade
from phiuto.knowledge.hygiene import normalise_text
from phiuto.knowledge.limits import DEFAULT_TOOL_CAPS, TurnCaps
from tests.agent_tables import QUOTE, source, table
from tests.stress.fuzz import Fuzz, scaled
from tests.test_public_mode import public_config

THREADS = 8                         # [S] the default live-turn count (profiles.CHAT_MAX_TURNS_DEFAULT) is also 8
KNOWN = ["Acme Industrial AB", "Mira Holmqvist", "Nordic Steel Oy"]


@functools.lru_cache(maxsize=1)
def _knowledge() -> Knowledge:
    """One loaded handbook for the whole file, built on first use (never at import)."""
    return Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)


def _refusal_or(fn: Callable[[Any], object]) -> Callable[[Any], object]:
    def call(value: Any) -> object:
        try:
            return fn(value)
        except ChatRefused as refusal:
            return ("refused", refusal.code)
    return call


def _grade(text: str) -> object:
    claims = [ProposedClaim(text, ("s1", "s2"), QUOTE), ProposedClaim(text[:40], ("s9",), text[:60])]
    return grade(claims, table(source("s1"), source("s2", tier="unreviewed")))


def _resolve(text: str) -> object:
    out = ChatAnswerOut(blocks=[BlockOut(claims=[ClaimOut(text=text, status="stated", source_ids=["s1"], quote=QUOTE)])],
                        suggestions=[text[:80]], lang="en", draft=False, intent_mode="none", steps=[])
    return answer.resolve(out, table(source("s1")), tool_calls=1, client_actions=sorted(actions.ACTION_IDS)).answer


FUNCTIONS: dict[str, Callable[[Any], object]] = {
    "normalise_text": normalise_text,
    "clean_text": _refusal_or(hygiene.clean_text),
    "public_chat_text": lambda t: chatnet.public_chat_text(t, known=KNOWN),
    "parse_chat_body": _refusal_or(lambda t: wire.parse_chat_body({"message": t, "screen": {"board": {"view": t[:30]}}})),
    "static_answer": lambda t: _knowledge().static_answer(t),
    "search": lambda t: _knowledge().handbook.index.search(t, limit=5),
    "grade": _grade,
    "resolve": _resolve,
}


def _inputs(name: str) -> list[str]:
    stream = Fuzz(f"threads_{name}")
    phrases = [*KNOWN, "the buyer's budget", "Phiuto costs", "What is a lead?", "Ask about the renewal date."]
    return [" ".join(stream.pick(phrases) if stream.rng.random() < 0.6 else stream.text(40) for _ in range(stream.rng.randint(1, 8)))
            for _ in range(scaled(40))]


@pytest.fixture
def fast_switching() -> Iterator[None]:
    """Thread switches every microsecond for the duration of one test, then the interval it had."""
    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        yield
    finally:
        sys.setswitchinterval(before)


@pytest.mark.parametrize("name", sorted(FUNCTIONS))
def test_threads_calling_a_pure_function_get_what_one_thread_gets(name: str, fast_switching: None) -> None:
    """Seen red 2026-10-07 (mutant: ``Index.search`` keeps its hits in one list on the shared index, cleared per call)."""
    fn, inputs = FUNCTIONS[name], _inputs(name)
    expected = [repr(fn(value)) for value in inputs]
    barrier = threading.Barrier(THREADS)
    results: dict[int, list[str]] = {}

    def worker(shift: int) -> None:
        order = inputs[shift:] + inputs[:shift]
        barrier.wait()
        got = [repr(fn(value)) for value in order]
        results[shift] = got[len(inputs) - shift:] + got[:len(inputs) - shift]

    threads = [threading.Thread(target=worker, args=(k * 7 % len(inputs),)) for k in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(results) == THREADS and all(got == expected for got in results.values()), name


def test_turn_caps_admit_exactly_each_cap_under_a_storm_of_threads(fast_switching: None) -> None:
    caps = TurnCaps()
    tools = sorted(DEFAULT_TOOL_CAPS)
    won: list[str] = []
    barrier = threading.Barrier(4 * THREADS)

    def worker(k: int) -> None:
        barrier.wait()
        for step in range(40):
            tool = tools[(k + step) % len(tools)]
            if caps.take(tool):
                won.append(tool)

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(4 * THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert {tool: won.count(tool) for tool in tools} == dict(DEFAULT_TOOL_CAPS)
    assert all(caps.left(tool) == 0 for tool in tools)
```

- [ ] **Step 2: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_concurrency.py -o addopts="" -p no:warnings -q`. Expected: `9 passed`.

- [ ] **Step 3: Mutation M16 (shared scratch state in the shared index).** File `backend/phiuto/knowledge/retrieval.py` (K0 Task 1). Replace exactly `hits: list[Hit] = []` with `hits = self.__dict__.setdefault("_scratch", []); hits.clear()`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/stress/test_stress_concurrency.py::test_threads_calling_a_pure_function_get_what_one_thread_gets[search]" -o addopts="" -p no:warnings -q`: expect `1 failed` (threads see each other's hits; red in 5 of 5 runs when checked). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 4: Checkpoint.** Report the run and the mutation row. Never stage or commit.

### Task 9: Determinism across hash seeds

**Files:** Create `backend/tests/stress/hashseed_probe.py`, `backend/tests/stress/test_stress_hashseed.py`.
**Interfaces:** Consumes `Knowledge` (K0), `grade`, `ProposedClaim`, `Source`, `SourceTable`, `fence` (K0a), `answer.resolve`, `ChatAnswerOut`, `BlockOut`, `ClaimOut`, `StepOut`, `chatnet.public_chat_text`, `wire.parse_chat_body`, `wire.SCREEN_KEYS`, `actions.ACTION_IDS` (BE0), `source`, `table`, `QUOTE`, `public_config`, `Fuzz`. Produces `hashseed_probe.probe() -> dict[str, Any]` (run as `python -B -m tests.stress.hashseed_probe` from `backend/`, prints one JSON document).

- [ ] **Step 1: Create the probe.** Create `backend/tests/stress/hashseed_probe.py` with exactly:

```python
"""Prints, as one JSON document, what the W1 functions return for a fixed set of inputs: ``test_stress_hashseed.py`` runs
it under several ``PYTHONHASHSEED`` values and compares the bytes (PY-13, master principle 6).

Run from ``backend/``: ``python -B -m tests.stress.hashseed_probe``. Every output is a list, a string or a number, never
a set or a frozenset printed in its iteration order (that order is the hash seed's business, not a defect); floats are
printed with ``repr`` so a difference in the last bit shows. No file is written; the handbook is read like any test.
"""

from __future__ import annotations

import json
from typing import Any

from phiuto.agent import actions, answer, chatnet, wire
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut, StepOut
from phiuto.knowledge import Knowledge
from phiuto.knowledge.claims import ProposedClaim, grade
from phiuto.knowledge.sources import Source, SourceTable, fence
from tests.agent_tables import QUOTE, source, table
from tests.stress.fuzz import Fuzz
from tests.test_public_mode import public_config

QUESTIONS = ("What is Phiuto?", "What is a lead?", "Do I need an API key?", "Who pays for this?", "Vad kostar det?",
             "How do I export my leads?", "show me the filters", "What does the evidence drawer show?",
             "How long is my scout kept?", "Is it free?", "What can a scout not do?", "price")


def _long_queries() -> list[str]:
    """Queries of more than ``QUERY_MAX_TERMS`` distinct terms drawn from the handbook's own words: which 64 terms are
    weighed, and the order their scores are summed in, must not depend on the hash seed."""
    knowledge = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)
    words = sorted({w.strip(".,;:()").lower() for e in knowledge.handbook.entries for w in e.text_en.split() if len(w) > 4})
    stream = Fuzz("hashseed_queries", seed=1)
    return [" ".join(stream.pick(words) for _ in range(120)) for _ in range(6)]


def _resolved() -> Any:
    out = ChatAnswerOut(blocks=[BlockOut(claims=[ClaimOut(text="Sweden had 4,300 open roles in 2025.", status="stated", source_ids=["s1", "s2"],
                                                         quote=QUOTE), ClaimOut(text="Ask the CFO first.", status="unknown", source_ids=[], quote="")])],
                        suggestions=["Ask about timing", "What grew 30% last year?"], lang="en", draft=True, intent_mode="act",
                        steps=[StepOut(action_id="leads.filter.set", args_json='{"search": "Acme Industrial"}')])
    resolved = answer.resolve(out, table(source("s1"), source("s2", tier="unreviewed"), source("s3")), tool_calls=1,
                              client_actions=sorted(actions.ACTION_IDS), action_requested=True, known=["Acme Industrial AB"])
    return {"answer": resolved.answer, "intent": resolved.intent}


def probe() -> dict[str, Any]:
    """Every output the comparison reads."""
    knowledge = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)
    static = [(a.source_id, a.closed, a.kind, repr(a.coverage)) if a else None for a in map(knowledge.static_answer, QUESTIONS)]
    index = knowledge.handbook.index
    searches = [[(h.id, repr(h.score), repr(h.coverage), h.matched) for h in index.search(q, limit=28)] for q in (*QUESTIONS, *_long_queries())]
    body = wire.parse_chat_body({"message": "Show the leads", "actions": sorted(actions.ACTION_IDS, reverse=True),
                                 "screen": {"board": {k: 1 for k in reversed(wire.SCREEN_KEYS["board"])}, "route": "run", "ui": {"nav_open": True}}})
    sources = SourceTable()
    sources.add(Source(id="s1", kind="page", tier="B", access="read", authors=("Ann Author", "Bo Byline", "Ann Author"), publisher="Stats",
                       title="Roles", text=QUOTE))
    claims = grade([ProposedClaim("Sweden had 4,300 open roles.", ("s1", "s9", "s1"), QUOTE)], sources)
    net = chatnet.public_chat_text("Phiuto runs on OpenAI. Mira Holmqvist wrote it. Ask Acme Industrial about price.", known=["Acme Industrial AB"])
    return {"static": static, "searches": searches, "screen": body.screen, "actions": list(body.actions), "grade": [repr(c) for c in claims],
            "bylines": list(sources.bylines()), "net": net, "fence": fence(sources["s1"], "line one\nline two"), "resolved": _resolved(),
            "entries": [e.id for e in knowledge.handbook.entries]}


if __name__ == "__main__":
    print(json.dumps(probe(), sort_keys=False, ensure_ascii=True))
```

- [ ] **Step 2: Write the test.** Create `backend/tests/stress/test_stress_hashseed.py` with exactly:

```python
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
    """Seen red 2026-10-07 (mutant: ``Index.search`` weighs ``list(set(...))`` of the query terms instead of the sorted list)."""
    if os.environ.get("PHIUTO_OFFLINE_NESTED") == "1":
        pytest.skip("starts subprocesses, which the nested offline run forbids; the outer stress run covers it")
    outputs = {seed: _probe(seed) for seed in SEEDS}
    first = json.loads(outputs[SEEDS[0]])
    assert first["searches"] and first["static"] and first["resolved"]["answer"]["blocks"]       # the probe measured something
    assert len(set(outputs.values())) == 1, {seed: len(out) for seed, out in outputs.items()}
```

- [ ] **Step 3: Run it.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_hashseed.py -o addopts="" -p no:warnings -q`. Expected: `1 passed` (about two seconds: three interpreters).

- [ ] **Step 4: Mutation M17 (the search iterates a set).** File `backend/phiuto/knowledge/retrieval.py` (K0 Task 1). Replace exactly `terms = sorted(list(dict.fromkeys(tokens(query[:QUERY_MAX_CHARS])))[:QUERY_MAX_TERMS])` with `terms = list(set(tokens(query[:QUERY_MAX_CHARS])))[:QUERY_MAX_TERMS]`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_stress_hashseed.py::test_the_w1_outputs_do_not_depend_on_the_hash_seed -o addopts="" -p no:warnings -q`: expect `1 failed` (three different outputs). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 5: Checkpoint.** Report the run and the mutation row. Never stage or commit.

### Task 10: The offline proof

**Files:** Create `backend/tests/stress/offline_plugin.py`, `backend/tests/stress/test_offline.py`.
**Interfaces:** Consumes pytest's plugin hooks (`pytest_configure`, `pytest_runtest_protocol`, `pytest_sessionfinish`, `pytest_terminal_summary`, `pytest.StashKey`), `sys.addaudithook`, and `fuzz.stress_seed` (Task 1). Produces the plugin module `tests.stress.offline_plugin` (`BLOCKED_EVENTS`, `BLOCKED_PREFIXES`, `SECRET_NAME`, `OfflineViolation`, `Recorder`, `RECORDER`) and its report `{"violations": [{"event", "test"}], "env_reads": [{"name", "test"}], "tests": int}` written to `PHIUTO_OFFLINE_REPORT`.

- [ ] **Step 1: Create the plugin.** Create `backend/tests/stress/offline_plugin.py` with exactly:

```python
"""A pytest plugin for the NESTED run of ``test_offline.py`` only: it makes "W1 calls no model and no network" a check.

Loaded with ``-p tests.stress.offline_plugin`` in a child process; a peer's normal ``pytest`` never loads it (it is not a
``conftest.py`` and no file imports it), and ``sys.addaudithook`` cannot be removed, which is why it lives only in the
child. It installs:

* an audit hook that RAISES :class:`OfflineViolation` on every event of :data:`BLOCKED_EVENTS` (a socket connect or name
  lookup, a process start, an ``exec``, an ``urllib`` request, an ``http.client`` connect) before the operation runs;
* a watch on ``os.environ`` that RECORDS (never raises) a read of a variable whose name looks like a secret, made while
  a frame of a watched file is on the stack: the paths the run was given plus ``phiuto/agent`` and ``phiuto/knowledge``.
  Only the name is recorded, never a value.

Every violation is recorded with the test that caused it, so one a test swallowed (``except Exception: pass``) still
fails the session. At the end it writes ``{"violations", "env_reads", "tests"}`` as JSON to ``PHIUTO_OFFLINE_REPORT``
when that is set, and prints one summary line.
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

BLOCKED_EVENTS = frozenset({
    "socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg",
    "subprocess.Popen", "os.system", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "urllib.Request",
    "http.client.connect", "ftplib.connect", "smtplib.connect", "webbrowser.open",
})
BLOCKED_PREFIXES = ("os.exec",)
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.IGNORECASE)
W1_PACKAGES = ("phiuto/agent/", "phiuto/knowledge/")
FRAMES_MAX = 80                  # stack frames looked at per environment read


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
        if isinstance(name, str) and SECRET_NAME.search(name) and self.watches(frame):
            self.env_reads.append({"name": name, "test": self.current})


def _watch_environ(recorder: Recorder) -> None:
    """Swap the class of ``os.environ`` for a subclass that tells ``recorder`` about every item read (``os.getenv``,
    ``environ.get``, ``in`` and ``[]`` all read through ``__getitem__``)."""
    base = type(os.environ)

    class WatchedEnviron(base):  # type: ignore[misc, valid-type]
        def __getitem__(self, key: Any) -> Any:
            recorder.env_read(key, sys._getframe(1))
            return super().__getitem__(key)

    os.environ.__class__ = WatchedEnviron


RECORDER = pytest.StashKey[Recorder]()


def pytest_configure(config: pytest.Config) -> None:
    watched = tuple(str(Path(arg.split("::")[0]).resolve()).replace(os.sep, "/") for arg in config.args if not arg.startswith("-"))
    recorder = Recorder(watched)
    config.stash[RECORDER] = recorder
    sys.addaudithook(recorder.audit)
    _watch_environ(recorder)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item: pytest.Item, nextitem: pytest.Item | None) -> None:
    recorder = item.config.stash[RECORDER]
    recorder.current = item.nodeid
    recorder.tests += 1


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    recorder = session.config.stash[RECORDER]
    if recorder.violations or recorder.env_reads:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
    target = os.environ.get("PHIUTO_OFFLINE_REPORT", "")
    if target:
        Path(target).write_text(json.dumps({"violations": recorder.violations, "env_reads": recorder.env_reads,
                                            "tests": recorder.tests}), encoding="utf-8")


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: pytest.Config) -> None:
    recorder = config.stash[RECORDER]
    terminalreporter.write_line(f"offline: {len(recorder.violations)} blocked event(s), {len(recorder.env_reads)} secret-shaped "
                                f"environment read(s), {recorder.tests} test(s)")
    for item in recorder.violations + recorder.env_reads:
        terminalreporter.write_line(f"offline: {item}")
```

- [ ] **Step 2: Write the tests.** Create `backend/tests/stress/test_offline.py` with exactly:

```python
"""The offline proof (SEC-06, TEST-03, PY-04): the W1 suites run again in a NESTED pytest with ``offline_plugin.py``
loaded, and that run must end with no blocked event (socket, name lookup, process, ``urllib``, ``http.client``) and no
secret-shaped environment read. Two negative controls (TEST-06) prove the plugin can fail: a socket connect a test
swallows still fails the run, and a process is stopped before it starts.

The plugin lives only in the child, so a peer's normal ``pytest`` run is untouched. The child gets a minimal
environment built here: ``PATH``, the stress knobs at scale 1, the recursion guard, and a private ``TMPDIR`` and
``HOME``; nothing else of the developer's shell, so no secret is even present in it. The nested run never runs this
file (``--ignore`` and the guard variable). It starts subprocesses, so it is a stress test, not a unit test (TEST-01).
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


def test_a_violation_the_test_swallowed_still_fails_the_run(tmp_path: Path) -> None:
    """Seen red 2026-10-07 (mutant: ``"socket.connect"`` removed from ``BLOCKED_EVENTS`` in the plugin)."""
    if os.environ.get(NESTED) == "1":
        pytest.skip(GUARD)
    probe = tmp_path / "test_offline_probe.py"
    probe.write_text(SWALLOWED, encoding="utf-8")
    done, report = _nested([str(probe)], tmp_path)
    assert "3 passed" in done.stdout and done.returncode == 1, done.stdout[-2_000:]
    assert [v["event"] for v in report["violations"]] == ["socket.connect"]
    assert [r["name"] for r in report["env_reads"]] == ["PHIUTO_X2_PROBE_" + "TOKEN"]


def test_a_process_is_stopped_before_it_starts(tmp_path: Path) -> None:
    if os.environ.get(NESTED) == "1":
        pytest.skip(GUARD)
    probe = tmp_path / "test_offline_process.py"
    probe.write_text(PROCESS, encoding="utf-8")
    done, report = _nested([str(probe)], tmp_path)
    assert "1 failed" in done.stdout and "OfflineViolation" in done.stdout, done.stdout[-2_000:]
    assert [v["event"] for v in report["violations"]] == ["subprocess.Popen"]
```

- [ ] **Step 3: Run the two negative controls first.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_offline.py -k "swallowed or stopped" -o addopts="" -p no:warnings -q`. Expected: `2 passed, 1 deselected` (about a second).

- [ ] **Step 4: Run the offline proof.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_offline.py -o addopts="" -p no:warnings -q`. Expected: `3 passed`; the first test takes as long as the W1 suites plus the stress files at scale 1 (about 30 s here). If it fails, the assertion message lists the first five blocked events or secret-shaped reads with the test that caused each: that is a W1 defect to report, never a reason to widen the plugin.

- [ ] **Step 5: Mutation M18 (the plugin no longer sees a connect).** File `backend/tests/stress/offline_plugin.py` (this task). Replace exactly `"socket.connect", "socket.getaddrinfo",` with `"socket.getaddrinfo",`. Run `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress/test_offline.py::test_a_violation_the_test_swallowed_still_fails_the_run -o addopts="" -p no:warnings -q`: expect `1 failed` (the probe's connect is no longer recorded; the probe's path is relative and does not exist, so nothing is reached). Restore with the inverse Edit and run it again: expect `1 passed`.

- [ ] **Step 6: Checkpoint.** Report the three runs, the mutation row, and the plugin's summary line from the nested run (`offline: 0 blocked event(s), 0 secret-shaped environment read(s), <n> test(s)`; to see it, run the nested command of `_nested` by hand with `PHIUTO_OFFLINE_NESTED=1` set). Never stage or commit.

### Task 11: The lane gate and the deep run

**Files:** none created or modified.
**Interfaces:** Consumes everything above. Produces the gate record for the controller's ledger.

- [ ] **Step 1: Default scale, three times.** `cd backend && time PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress -o addopts="" -p no:warnings -q`, three times. Expected each time: `103 passed`, no warning, no stray output (TEST-09). Record the three times; on the machine this plan was checked on: see "How this plan was checked" (the nested offline run included).
- [ ] **Step 2: Another hash seed and another fuzz seed.** `cd backend && PYTHONHASHSEED=4242 PHIUTO_STRESS_SEED=1 PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress -o addopts="" -p no:warnings -q`. Expected: `103 passed`. A failure here is a real counterexample, not a flake: its message names the seed and the iteration; report it (TEST-10), never retry it to green.
- [ ] **Step 3: Every file alone (TEST-04).** For each `f` in `backend/tests/stress/test_*.py`: `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest "$f" -o addopts="" -p no:warnings -q`. Expected: the per-file counts of Tasks 1 to 10 (13; 8; 20; 6; 16; 10; 17; 9; 1; 3).
- [ ] **Step 4: The rest of the backend is untouched.** `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest -p no:warnings -q 2>&1 | tail -3`. Expected: every test that passed before still passes (the protocol's baseline P7) plus this suite's 103 passed. `git status --short backend/tests/stress` shows exactly the 14 files of the file map; nothing else of ours changed.
- [ ] **Step 5: The deep run (exit gate and on request; not at every lane gate).** `cd backend && time PHIUTO_STRESS_SCALE=20 PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/stress -o addopts="" -p no:warnings -q`. Expected: `103 passed`; record the time (measured when this plan was checked: see below). The nested offline run stays at scale 1 by design (it proves "offline", not strength).
- [ ] **Step 6: Checkpoint.** Report Steps 1 to 5 with their counts and times, the 24 mutation rows of Tasks 1 to 10 (each RED then GREEN). Never stage or commit.

## Spec questions

- **SQ1.** The standards ask for "an adversarial test at 10x the cap" (ST-01). Where a function cuts its input first, a ratio at 4x is the sharper check (the cost past the cap must be flat), so the cap tests compare 4N with N under `CAP_RATIO_MAX = 1.5`; only the static door needs a far larger factor (250x) because two later caps hide its own (Review Focus 4). The wire's ten-times rows stay as literal 10x bodies.
- **SQ2.** RULED YES by the controller (2026-10-07): `project_frame` checks an intent step's id against the action table and its tier against the table's tier for that id, and a step frame's tool against `TOOL_NAMES` and its label against that tool's `STEP_LABELS` sentence. Pinned in Task 3.
- **SQ3.** `wire.parse_chat_body` accepts any `scout` string of at most 128 characters, NUL and lone surrogates included, unstripped. The backend spec says a bad token is answered by the resolver with `not_found`, so this is consistent and not a finding; BE2's resolver must refuse it before it reaches a log line.
- **SQ4.** `retrieval.stem` is not idempotent (`stem(stem(w))` differs for 51 of 5,000 generated words: stripping a final silent letter can expose a suffix). The index applies it once to documents and queries alike, so the plan asserts no idempotence; a later caller that stems twice would need it.
- **SQ5.** `limits.tool_deadline("search_trusted_web", inf)` is `inf` (all other tools stay within their own deadline for every float, NaN included). A deadline of infinity is "no deadline" and the wall clock is never infinite, so the plan accepts it.
- **SQ6.** A loader error names an unknown placeholder (`unknown placeholder {retention_dys}`), a fragment of the reviewed text. K0's own test accepts this; the plan's sentinel test therefore places its sentinel outside braces.
- **SQ7.** The nested offline run re-runs the stress files at scale 1, which roughly doubles the stress part of the lane gate (about 12 s twice). Running only the W1 unit suites in the child would halve it, but then the stress files themselves would not be proven offline.
- **SQ9.** RULED by the controller (2026-10-07): S0's `test_agent_standards.py` is pure `ast` (no subprocess), so it stays in the nested offline run, which collects every `tests/test_agent_*.py`.
- **SQ8.** The benign corpus and its false-positive budget (`FALSE_POSITIVE_BUDGET = 0.01`, 0 of 3,000 measured) are plan-authored [S]; BE0's fixed benign file stays the reviewed one.

## Exit gate checklist

| Item | Task | Command that proves it |
|---|---|---|
| Harness seeded, knobs fail closed, failure message names seed, iteration and the escaped input (ST-02) | 1 | `uv run pytest tests/stress/test_stress_harness.py ...` (13 passed) |
| Properties over every module group, each with a named mutant seen RED then GREEN (ST-03, ST-10) | 1 to 10 | the 24 mutation rows M1 to M24 |
| Ratios, 10x caps and structural bounds (ST-01, ST-04) | 2 to 7 | the per-task runs |
| Memory: peaks at the caps, past the fence's cap, 1,000 distinct inputs (ST-05) | 7 | `uv run pytest tests/stress/test_stress_memory.py ...` (17 passed) |
| Concurrency: 8 threads equal one, `TurnCaps` exact under a storm (ST-06) | 8 | `uv run pytest tests/stress/test_stress_concurrency.py ...` (9 passed) |
| Determinism under `PYTHONHASHSEED` 0, 1, 12345 (PY-13) | 9 | `uv run pytest tests/stress/test_stress_hashseed.py ...` (1 passed) |
| Offline proof: no socket, process or secret-shaped read in the W1 suites, with two negative controls (SEC-06, TEST-03, TEST-06) | 10 | `uv run pytest tests/stress/test_offline.py ...` (3 passed) |
| Default scale stable three times and under another hash seed and fuzz seed; deep scale green (ST-09) | 11 | Task 11 Steps 1, 2 and 5 |
| The five fixed findings X2-01 to X2-05 asserted, each fix guarded by a reverting mutant | 2 to 5 | M19 to M24 |
| No file outside `backend/tests/stress/` created or changed; no dependency; no network | 11 | Task 11 Step 4; the offline proof |

## How this plan was checked

Checked on 2026-10-07 in a private scratch tree, never in the repository, twice. The tree was a copy of the live `backend/phiuto` and `backend/tests` (plus read-only copies of `docs/`, `identity/`, the committed `.claude/` files, the root documents and `frontend/src`, which K0's hygiene scan reads), with the three plans applied as a literal follower would: K0a replayed through its own replay markers (every K0a mutation row red; its one whole-suite marker stopped on `tests/test_config.py::test_the_register_sidecar_reads_its_flags_in_the_same_words_as_the_server`, an existing peer test that fails in the scratch copy and touches no W1 file), then BE0's file blocks, then K0's blocks and appends.

First check (plan versions K0a `28cab552db0f7258`, BE0 `df952bc4a8cea38a`, K0 `00903c9d2e1180e7`): 89 passed and 9 xfailed; the nine `xfail(strict=True)` tests were the five findings, and each proposed fix applied in scratch turned its tests into `XPASS(strict)`. The owners then fixed all five and the controller ruled SQ2 and SQ9.

Second check, on the fixed plans (sha256 prefixes of the files in `docs/superpowers/plans/`): K0a `0eda286e811f22fd`, BE0 `7c30648536158e32`, K0 `00903c9d2e1180e7`. On that tree the W1 suites gave 1,121 passed and 2 xfailed (K0's two D-K1 markers). This plan's 15 code blocks were extracted from the rendered plan text by a script (stub first, then the replacing block) and compared byte for byte with the draft files. The stub step gave 13 failed (`NotImplementedError`), the harness 13 passed. The whole suite at the default scale gave `103 passed` three times, in 40.4, 39.8 and 39.8 s of wall time on this machine (the nested offline run, about 30 s with the W1 suites at about 18 s of it, included); with `PYTHONHASHSEED=4242 PHIUTO_STRESS_SEED=1` it gave `103 passed` in 39.8 s; each file run alone gave the per-file counts of Task 11 Step 3; the deep run (`PHIUTO_STRESS_SCALE=20`) gave `103 passed` in 118 s. The nested run reported 0 blocked events and 0 secret-shaped environment reads. In the first check, five further fuzz seeds (1, 2, 3, 99, 4242) gave the same counts on the stress files.

All 24 mutation rows were parsed out of this plan's own text and run by script on the extracted tree: each turned exactly its named test RED for the stated reason (checked from the failure line: for example M6 ratio 4.1, M11 3.7, M12 8.9, M14 153,691 bytes retained, M15 peaks 0.66 MB against 6.66 MB, M5 224 of 1,000 answers altered, M23 2,000 bylines against a cap of 200, M24 18,002 characters against 12,000) and GREEN after the inverse edit; M16 was red in 5 of 5 repeated runs. With this plan file placed in the scratch `docs/superpowers/plans/`, K0's hygiene scan (`test_knowledge_handbook.py`, `test_knowledge_closed.py`) stayed green: the plan shares no eight-word window with visitor text. Not checked: a run inside the real shared tree with the peers' uncommitted edits, Python other than 3.13.12 on macOS, and S0's `test_agent_standards.py`, which did not exist in the scratch tree (the nested run will collect it; SQ9).
