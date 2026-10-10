"""``knowledge.hygiene.normalise_text``: the one Python implementation of the unseen-character rule (RC23).

Strip first, then NFC; keep case, tabs and line breaks. The corpus is inline and written in escapes, so no invisible
character is committed; the shared ``hostile_corpus.json`` is written later (BE0) and extends it. The frontend's
``normalizeText`` is the TypeScript twin and reads the same cases.

Mutations (hand mutation, exact-string Edit, restore with the inverse Edit):
seen red 2026-10-06: ``return unicodedata.normalize("NFC", _STRIPPED.sub("", text))`` replaced by
    ``return htmltext.normalise(text)`` (case and newline lost: ``test_case_tabs_and_line_breaks_are_kept``);
seen red 2026-10-06: the same line replaced by ``return _STRIPPED.sub("", unicodedata.normalize("NFC", text))``
    (NFC before the strip: ``test_strip_comes_before_nfc``);
seen red 2026-10-07: ``(0x2066, 0x2069)`` in ``STRIPPED_RANGES`` widened to ``(0x2066, 0x206A)``
    (``test_the_boundary_corpus_file_is_exactly_what_the_ranges_generate``);
seen red 2026-10-07: the body of ``drop_surrogates`` replaced by ``return text``
    (``test_drop_surrogates_removes_lone_halves_and_keeps_whole_pairs``).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from phiuto.knowledge.hygiene import STRIPPED_RANGES, drop_surrogates, normalise_text

CORPUS = Path(__file__).resolve().parent / "fixtures" / "knowledge" / "strip_corpus.json"

# (id, input, expected). Every invisible character is an escape.
MINI_CORPUS = [
    ("plain", "SCB source", "SCB source"),
    ("case-and-newline", "SCB\nsource", "SCB\nsource"),
    ("tab-kept", "a\tb", "a\tb"),
    ("two-newlines-kept", "one\n\ntwo", "one\n\ntwo"),
    ("zwsp", "a\U0000200bb", "ab"),
    ("zero-width-marks", "a\U0000200c\U0000200d\U0000200e\U0000200fb", "ab"),
    ("word-joiner", "a\U00002060b", "ab"),
    ("bom", "\U0000feffabc", "abc"),
    ("nul", "a\x00b", "ab"),
    ("c0-bell", "a\x07b", "ab"),
    ("carriage-return", "a\r\nb", "a\nb"),
    ("c1-nel", "a\x85b", "ab"),
    ("c1-last", "a\x9fb", "ab"),
    ("bidi-override", "a\U0000202eb", "ab"),
    ("bidi-isolates", "a\U00002066b\U00002069c", "abc"),
    ("tag-A", "a\U000e0041b", "ab"),
    ("tag-block-ends", "a\U000e0000b\U000e007fc", "abc"),
    ("tag-spelled-instruction", "ok\U000e0069\U000e0067\U000e006e\U000e006f\U000e0072\U000e0065", "ok"),
    ("strip-then-compose", "e\U0000200b\U00000301", "\U000000e9"),
    ("nfd-to-nfc", "a\U0000030a", "\U000000e5"),
    ("already-nfc", "\U000000e5\U000000e4\U000000f6", "\U000000e5\U000000e4\U000000f6"),
    ("line-separator-kept", "a\U00002028b\U00002029c", "a\U00002028b\U00002029c"),
    ("grapheme-joiner-kept", "a\U0000034fb", "a\U0000034fb"),
    ("soft-hyphen-kept", "a\U000000adb", "a\U000000adb"),
    ("del-kept", "a\x7fb", "a\x7fb"),
    ("astral-kept", "a\U0001f600b", "a\U0001f600b"),
    ("empty", "", ""),
]


@pytest.mark.parametrize("case_id, text, expected", MINI_CORPUS, ids=[c[0] for c in MINI_CORPUS])
def test_the_mini_corpus(case_id, text, expected):
    assert normalise_text(text) == expected


def test_case_tabs_and_line_breaks_are_kept():
    """The datamark and the model's reading depend on them: this is not ``htmltext.normalise`` (NFKC, case-fold,
    whitespace collapse)."""
    assert normalise_text("SCB\nsource") == "SCB\nsource"
    assert normalise_text("Source:\tScb  \n\nSCB") == "Source:\tScb  \n\nSCB"


def test_strip_comes_before_nfc():
    """U+0065 U+200B U+0301 is ONE code point: composing first leaves the zero-width space between the letter and its
    accent, and stripping afterwards leaves two."""
    out = normalise_text("e\U0000200b\U00000301")
    assert out == "\U000000e9" and len(out) == 1


def test_the_output_is_always_nfc_and_the_function_is_idempotent():
    import unicodedata
    for _, text, _ in MINI_CORPUS:
        once = normalise_text(text)
        assert unicodedata.is_normalized("NFC", once) and normalise_text(once) == once


def test_every_stripped_range_is_removed_at_both_ends():
    for low, high in STRIPPED_RANGES:
        assert normalise_text(f"a{chr(low)}b") == "ab" and normalise_text(f"a{chr(high)}b") == "ab"


@pytest.mark.parametrize("point", [0x09, 0x0A, 0x20, 0x7F, 0xA0, 0x200A, 0x2010, 0x2028, 0x2029, 0x205F, 0x2061,
                                   0x2065, 0x206A, 0xFEFE, 0xFF00, 0xDFFFF, 0xE0080])
def test_the_code_point_next_to_a_stripped_range_is_kept(point):
    assert normalise_text(f"a{chr(point)}b") == f"a{chr(point)}b"


def test_the_ranges_name_exactly_the_documented_set():
    assert STRIPPED_RANGES == ((0x0, 0x8), (0xB, 0x1F), (0x80, 0x9F), (0x200B, 0x200F), (0x2060, 0x2060),
                               (0xFEFF, 0xFEFF), (0x202A, 0x202E), (0x2066, 0x2069), (0xE0000, 0xE007F))


@pytest.mark.parametrize("value", [None, 3, b"abc", ["a"]])
def test_a_value_that_is_not_text_is_empty_and_nothing_raises(value):
    assert normalise_text(value) == ""


def test_a_lone_surrogate_does_not_raise():
    assert normalise_text("a\U0000d800b") == "a\U0000d800b"


def test_a_long_run_of_hostile_characters_is_linear():
    """A ratio, not a wall-clock ceiling (ST-04): four times the input costs well under eight times the time (measured
    4.0, best of three after a warm-up)."""
    import time

    def best_of_three(count):
        text = "\U0000200b" * count + "x" + "\U000e0041" * (count // 4)
        times = []
        for _ in range(3):
            start = time.perf_counter()
            assert normalise_text(text) == "x"
            times.append(time.perf_counter() - start)
        return min(times)

    best_of_three(100_000)
    assert best_of_three(2_000_000) / best_of_three(500_000) < 8


def test_drop_surrogates_removes_lone_halves_and_keeps_whole_pairs():
    """A JSON "\\ud83d" (an emoji a search engine cut in half) is a lone surrogate: ``normalise_text`` keeps it, and UTF-8
    cannot carry it, so a tool result holding one would fail the model request."""
    assert drop_surrogates("a\U0000d83db\U0000dc00c\U0000d800") == "abc"
    assert drop_surrogates("smile \U0001f600 and e\U00000301") == "smile \U0001f600 and e\U00000301"
    assert drop_surrogates("") == "" and drop_surrogates(None) == "" and drop_surrogates(b"x") == ""
    assert drop_surrogates("a\U0000d83db").encode("utf-8") == b"ab"
    # the range ends exactly at the surrogates: its neighbours are kept (K0a-T2 review: a range widened to U+E000 survived)
    # seen red 2026-10-10 (scratch copy): ``_SURROGATES`` widened to end at U+E000; and to start at U+D7FF
    assert drop_surrogates("a\U0000d7ffb\U0000e000c") == "a\U0000d7ffb\U0000e000c"


# ── the edge corpus the frontend twin reads ─────────────────────────────────────────────────────────────────────────

# Default-ignorable code points the shared strip set KEEPS on purpose (the agent-side ``strip_links`` drops them later),
# so a twin that started stripping one goes red on its side (X3 lane M9: U+034F had no row). seen red 2026-10-10
# (scratch copy): ``(0x034F, 0x034F)`` added to ``STRIPPED_RANGES`` -> the edge-row test ("ab" != "a<CGJ>b").
KEPT_ON_PURPOSE = (0x034F,)


def boundary_rows() -> list[dict[str, object]]:
    """One row per end of every stripped range and per code point next to one: the text and what ``normalise_text``
    must return, as code-point arrays. Generated from ``STRIPPED_RANGES``, so it is complete by construction."""
    def inside(cp):
        return any(low <= cp <= high for low, high in STRIPPED_RANGES)
    points = sorted({cp for low, high in STRIPPED_RANGES for cp in (low - 1, low, high, high + 1) if cp >= 0}
                    | set(KEPT_ON_PURPOSE))
    return [{"id": f"U+{cp:04X}", "cp": [97, cp, 98], "normalised": [97, 98] if inside(cp) else [97, cp, 98]} for cp in points]


def test_every_edge_row_is_what_normalise_text_returns():
    for row in boundary_rows():
        assert normalise_text("".join(map(chr, row["cp"]))) == "".join(map(chr, row["normalised"])), row["id"]


def test_the_boundary_corpus_file_is_exactly_what_the_ranges_generate():
    """FE0a's ``normalize.test.ts`` reads this file, so a range edited on one side only turns a test red on that side.
    The file is ASCII and holds numbers only. Regenerate it from ``backend/`` with:
    ``uv run python -c "import json, tests.test_knowledge_hygiene as t; open('tests/fixtures/knowledge/strip_corpus.json', 'w').write('[\\n' + ',\\n'.join(json.dumps(r) for r in t.boundary_rows()) + '\\n]\\n')"``"""
    text = CORPUS.read_text(encoding="utf-8")
    assert text.isascii() and json.loads(text) == boundary_rows()
