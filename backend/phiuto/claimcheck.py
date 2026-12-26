"""A draft may not say what no verified fact says (``docs/PIPELINE-STEP-5-6-7`` V4).

An approach draft already has to cite the numbered, code-verified facts it rests on, and a draft that cites none is
refused. That proves the model looked at the facts; it does not prove the opener stays inside them. A number, a name or a
tool that no cited fact contains is exactly how a model "personalises" with something it made up. This module reads a
draft the way a careful sales manager would: every figure — and, in ``full`` mode, every proper name — in a sentence must
be found in the facts that sentence cites, or be one of the few names that are obviously allowed (the company, the seller,
the person's own name and title). A sentence with a token nobody can vouch for is removed; if nothing is left of the part
the seller would actually say, the draft is refused.

Pure and total: no I/O, no clock, no model; never raises on any text. Linear time (each pattern has one reading — no
nested unbounded quantifiers), so a hostile page's words cannot stall the loop.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .htmltext import normalise

# ── numbers ──────────────────────────────────────────────────────────────────────────────────────────────────────────
# a space groups thousands and nothing else: "In 2026 300 joined" is two figures, "12 500" is one
_NUMBER = re.compile(r"(?<!\d)\d{1,3}(?: \d{3}(?!\d))+(?:[.,]\d+)?|\d+(?:[.,]\d{1,3})*")
# the spaces Swedish and French typography group thousands with (no-break, thin, narrow no-break, figure, …)
_SPACES = re.compile("[\u00a0\u2000-\u200a\u202f\u205f]")
# "B2B", "D2C", "P2P": the 2 is a letter of the word, not a figure anybody states
_TO = re.compile(r"(?<![^\W_])[^\W\d_]2[^\W\d_](?![^\W_])")
# a written date is one figure: its month and day are no counts anybody may quote
_DATE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
_THOUSANDS = re.compile(r"\d{1,3}(?:[.,  ]\d{3})+")


def number_key(raw: str) -> str:
    """One spelling of a figure: "12 500", "12.500" and "12,500" are twelve thousand five hundred; "3,5" and "3.5" are
    three and a half; "3.50" is "3.5". A grouping that is not thousands is a decimal."""
    text = raw.strip().replace(" ", " ")
    if _THOUSANDS.fullmatch(text):
        return re.sub(r"[.,\s]", "", text)
    text = text.replace(" ", "").replace(",", ".")
    if text.count(".") > 1:                                  # "1.2.3": not a figure; keep it as the digits it has
        return re.sub(r"\D", "", text)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.lstrip("0") or "0"


def numbers(text: str) -> list[str]:
    """Every figure in ``text``, as :func:`number_key` spells it; a date is one figure, spelled as written."""
    plain = _TO.sub(" ", _SPACES.sub(" ", text or ""))
    return _DATE.findall(plain) + [number_key(m.group(0)) for m in _NUMBER.finditer(_DATE.sub(" | ", plain))]


# ── names ────────────────────────────────────────────────────────────────────────────────────────────────────────────
_WORD = re.compile(r"[^\W\d_][\w'’-]*", re.UNICODE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
# a full stop that ends no sentence
_ABBREVIATIONS = frozenset({"ab", "dr", "mr", "mrs", "ms", "st", "nr", "ca", "inc", "ltd", "gmbh", "co", "kr", "bl", "t.ex",
                            "m.fl", "osv", "etc", "vs", "approx", "no", "tel", "fig", "e.g", "i.e"})
# capitalised for a reason that says nothing about a claim: weekdays, months and the frame of a letter
_COMMON_CAPS = frozenset("""januari februari mars april maj juni juli augusti september oktober november december january
    february march may june july august måndag tisdag onsdag torsdag fredag lördag söndag monday tuesday wednesday thursday
    friday saturday sunday hej hi hello dear hallo bästa kära thanks tack regards hälsningar""".split())


def fold(text: str) -> str:
    """``text`` lower-cased with accents removed — how two spellings of one name are compared."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def sentences(text: str) -> list[str]:
    """``text`` as its sentences, in order, without splitting after an abbreviation ("Acme AB. Their …" is two sentences,
    "Dr. Smith" is not). Concatenating the result with single spaces gives back the text up to its whitespace."""
    out: list[str] = []
    for piece in _SENTENCE_END.split((text or "").strip()):
        if not piece:
            continue
        words = out[-1].rstrip(".!?").split() if out else []
        previous = words[-1].casefold() if words else ""
        if out and out[-1].endswith(".") and previous in _ABBREVIATIONS:
            out[-1] = f"{out[-1]} {piece}"
        else:
            out.append(piece)
    return out


def names(sentence: str, *, acronyms_only: bool = False) -> list[str]:
    """The proper names in one sentence: capitalised words that do not start it, and ALL-CAPS acronyms of two or more
    letters wherever they stand. ``acronyms_only`` for languages that capitalise every noun."""
    found: list[str] = []
    for index, match in enumerate(_WORD.finditer(sentence)):
        word = match.group(0).strip("'’-")
        letters = [c for c in word if c.isalpha()]
        if len(letters) < 2:
            continue
        shouting = all(c.isupper() for c in letters)
        titled = word[0].isupper() and not shouting
        if shouting or (titled and index > 0 and not acronyms_only):
            if fold(word) not in _COMMON_CAPS:
                found.append(fold(word))
    return found


# ── the gate ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Verdict:
    sentence: str
    supported: bool
    unsupported: tuple[str, ...] = ()


def _vouched(facts: Iterable[str], allowed: Iterable[str]) -> tuple[set[str], str, set[str]]:
    """What the cited facts and the allowed names vouch for: their figures, their text folded, their words."""
    facts = list(facts)
    joined = " ".join(facts)
    allowed_text = " ".join(allowed)
    words = {fold(m.group(0)) for m in _WORD.finditer(f"{joined} {allowed_text}")}
    figures = {n for fact in facts for n in numbers(fact)}      # fact by fact: two facts never make one figure
    figures |= {n[:4] for n in figures if _DATE.fullmatch(n)}   # "in 2026" rests on a fact dated 2026-12-05
    return figures, fold(joined), words | {fold(a) for a in allowed if a}


def check(text: str, facts: Sequence[str], allowed: Iterable[str] = (), *, mode: str = "numbers",
          acronyms_only: bool = False) -> list[Verdict]:
    """One :class:`Verdict` per sentence of ``text``. A figure is supported when some fact has it; in ``full`` mode a name
    is supported when its folded form occurs in the facts' text or is one of the ``allowed`` names' words."""
    vouched_numbers, folded_facts, vouched_words = _vouched(facts, allowed)
    out: list[Verdict] = []
    for sentence in sentences(text):
        bad = [f"#{n}" for n in numbers(sentence) if n not in vouched_numbers]
        if mode == "full":
            bad += [n for n in names(sentence, acronyms_only=acronyms_only)
                    if n not in vouched_words and n not in folded_facts]
        out.append(Verdict(sentence, not bad, tuple(dict.fromkeys(bad))))
    return out


def as_checked(text: str, quote: str) -> str:
    """``text`` — a model's reading of ``quote`` — when the quote carries every figure it states, else the quote itself
    (``""`` where there is no quote): a figure nobody published is never passed on."""
    return text if all(v.supported for v in check(text, [quote])) else quote


def supported_text(text: str, facts: Sequence[str], allowed: Iterable[str] = (), *, mode: str = "numbers",
                   acronyms_only: bool = False) -> tuple[str, int]:
    """``text`` without its unsupported sentences, and how many were removed."""
    if mode == "off" or not (text or "").strip():
        return text, 0
    verdicts = check(text, facts, allowed, mode=mode, acronyms_only=acronyms_only)
    kept = [v.sentence for v in verdicts if v.supported]
    return " ".join(kept), len(verdicts) - len(kept)


# ── filler: the phrases that make a cold message read as one ─────────────────────────────────────────────────────────
FILLER = ("hope this finds you well", "hope you're well", "hope you are well", "game-changer", "game changer",
          "synergy", "synergies", "revolutionary", "cutting-edge", "cutting edge", "best-in-class", "world-class",
          "leverage our", "touch base", "circle back", "quick call", "pick your brain", "i came across your",
          "hoppas att du mår bra", "hoppas du har det bra", "banbrytande", "revolutionerande", "i framkant",
          "världsledande", "synergieffekter", "ta en kaffe")
FILLER_RISK = "The draft contains filler wording."


def has_filler(*texts: str) -> bool:
    """Does any of ``texts`` contain a phrase of :data:`FILLER` (case-, space- and apostrophe-style-insensitive)?"""
    haystack = " ".join(normalise(t or "") for t in texts)
    return any(phrase in haystack for phrase in FILLER)
