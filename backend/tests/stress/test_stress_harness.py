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
    """Seen red 2026-10-09 (scratch copy): the ratio divided by the large time instead of the small."""
    assert cpu_ratio(_linear, lambda n: "ab" * n, 20_000) < fuzz.LINEAR_RATIO_MAX
    assert cpu_ratio(_quadratic, lambda n: "ab" * n, 150) > fuzz.LINEAR_RATIO_MAX


def test_cpu_pair_calibrates_the_repeat_count_so_a_fast_call_is_timed_above_the_timer_floor() -> None:
    """A no-op call lasts well under a microsecond: timed once, the ratio would be timer noise. The calibration loop
    doubles the repeat count until one measurement of the small input lasts ``TIMER_FLOOR_NS``, so the small input is
    called far more than the four times (one warm-up, best of three) an uncalibrated pair makes (X2 lane, Ha-b).

    Seen red 2026-10-10 (scratch copy): the ``while`` calibration loop removed from ``cpu_pair`` -> 4 calls.
    """
    calls = {"small": 0, "large": 0}

    def count(which: str) -> None:
        calls[which] += 1

    fuzz.cpu_pair(count, "small", "large")
    assert calls["small"] > 100 and calls["large"] > 4            # the large input is timed with the same repeat count


def test_the_memory_helpers_see_an_allocation_and_a_retained_cache() -> None:
    assert peak_alloc(lambda: bytearray(4_000_000)) >= 4_000_000
    assert peak_alloc(lambda: None) < 10_000
    cache: dict[int, bytes] = {}
    assert retained_growth(lambda i: cache.setdefault(i, b"x" * 10_000), list(range(220))) >= 2_000_000
    assert retained_growth(lambda i: b"x" * 10_000, list(range(220))) < 50_000
