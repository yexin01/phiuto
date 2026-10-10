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
    """Seen red 2026-10-09 (scratch copy; mutant: the bidi range ``(0x202A, 0x202E)`` deleted from ``STRIPPED_RANGES``)."""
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
    """Seen red 2026-10-09 (scratch copy; mutant: ``strip_text`` drops surrogates after ``normalise_text`` again, finding X2-03)."""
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


def test_clean_input_refuses_a_total_just_over_the_cap_and_accepts_one_just_under_it() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: the ``INPUT_TOTAL_MAX`` comparison in ``clean_input`` removed)."""
    cap = hygiene.INPUT_TOTAL_MAX
    word = "alpha beta gamma delta. "
    def fill(n: int) -> str:
        return (word * (n // len(word) + 1))[:n].strip().ljust(n, "x")

    def total(extra: int) -> tuple[str, list[dict[str, str]]]:
        # every part inside its own cap (2,000 and 3,000); the parts together reach ``cap + extra``
        parts = [2_000, *[3_000] * 4, cap - 2_000 - 12_000 + extra]
        parts = [p for p in parts if p > 0]
        return fill(parts[0]), [{"role": "user", "text": fill(n)} for n in parts[1:]]

    message, history = total(0)
    assert len(message) + sum(len(h["text"]) for h in history) == cap
    cleaned, items = hygiene.clean_input(message, history)                      # at the cap: accepted
    assert len(cleaned) + sum(len(h["text"]) for h in items) == cap
    message, history = total(1)
    assert len(message) + sum(len(h["text"]) for h in history) == cap + 1
    with pytest.raises(ChatRefused) as caught:
        hygiene.clean_input(message, history)
    assert caught.value.code == "chat_input_refused"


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
