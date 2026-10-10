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
