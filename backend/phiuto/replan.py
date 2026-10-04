"""What a wave got wrong, said to the next one (``docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md`` D5).

A new wave used to look somewhere new by rewording the question from the sectors and from the good matches; it never
heard WHY the candidates before it were turned away. When one wave is mostly directories, or mostly the wrong country,
the next is likely to repeat it. :func:`rejection_digest` reads the rejections a wave added and returns a few fixed
sentences the search brief can carry.

Deliberately small and closed: the output is chosen from a fixed table of sentences, never built from a rejection's
words, so no company name, address, quote or person can reach a model prompt through it — and a rejection it cannot
place is left out rather than guessed at.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .htmltext import fold_letters

from .models import GoalSpec, Rejected

_SENTENCES = {
    "directory": "Return companies' own websites — not directories, marketplaces, listing pages, aggregators or media.",
    "geography": "Stay inside the target geography; several candidates were outside it.",
    "not_for": "Avoid the kinds of company named in the not-for criteria.",
    "sector": "Match the target sector and attributes more closely; several candidates did not.",
    "known": "Skip companies already found, and the seller's own customers and competitors.",
}
_DIRECTORY_WORDS = ("directory", "aggregator", "listing", "marketplace", "media page")
_NOT_FOR = "is not this kind of company"
_MAX_LINE = 160


def _bucket(rejected: Rejected, goal: GoalSpec) -> str | None:
    """The one table row a rejection belongs to, or None. A hard criterion's rejection starts with that criterion's own
    text (``qualify.assess_company`` writes ``"{criterion} — {reason}"``): the longest criterion text that is a prefix
    wins, so one criterion that begins with another's words cannot be mistaken for it."""
    reason = rejected.reason.casefold()
    if rejected.reason_code == "unresolvable_entity" and any(word in reason for word in _DIRECTORY_WORDS):
        return "directory"
    if rejected.reason_code in {"duplicate", "excluded_by_seller"}:
        return "known"
    if rejected.reason_code != "failed_hard_criterion":
        return None
    best: tuple[int, str] | None = None
    for criterion in goal.criteria:
        text = criterion.text.casefold()
        if text and reason.startswith(text) and (best is None or len(text) > best[0]):
            best = (len(text), criterion.id)
    if best is None:
        return "not_for" if reason.startswith(_NOT_FOR) else None
    if best[1] == "C-geo":
        return "geography"
    if best[1].startswith("C-d") or reason.startswith(_NOT_FOR):
        return "not_for"
    return "sector"


def bucket_counts(rejected: Sequence[Rejected], goal: GoalSpec) -> tuple[tuple[str, int], ...]:
    """How many of ``rejected`` fall in each bucket (``directory``, ``geography``, ``not_for``, ``sector``, ``known``), as
    ``(bucket, count)`` pairs in the table's order — the numbers the evaluator reads (``evaluator.WaveSnapshot``). A
    rejection that fits no bucket is not counted, and no word of a rejection is kept."""
    placed = Counter(bucket for r in rejected if (bucket := _bucket(r, goal)) is not None)
    return tuple((kind, placed[kind]) for kind in _SENTENCES if placed[kind])


def rejection_digest(rejected: Sequence[Rejected], goal: GoalSpec, *, min_count: int = 3, min_share: float = 0.25,
                     limit: int = 3) -> list[str]:
    """Up to ``limit`` fixed sentences for the kinds of mistake that account for at least ``min_count`` and ``min_share``
    of a wave's rejections, commonest first (ties in the table's order, so the same rejections always give the same
    lines). ``[]`` for no rejections or none that stand out."""
    placed = Counter(bucket for r in rejected if (bucket := _bucket(r, goal)) is not None)
    total = len(rejected)
    if not total:
        return []
    order = list(_SENTENCES)
    standing = [(bucket, n) for bucket, n in placed.items() if n >= min_count and n / total >= min_share]
    standing.sort(key=lambda item: (-item[1], order.index(item[0])))
    return [_SENTENCES[bucket][:_MAX_LINE] for bucket, _n in standing[:max(0, limit)]]


# ── R3: a wave never re-asks a question ──────────────────────────────────────────────────────────────────────────────

_WORD = re.compile(r"[^\W_]{3,}", re.UNICODE)
# words that carry no question: the frame every angle is written in, in English and Swedish
_FRAME = frozenset("""the and for that with are from not any all return these those their them who whose which where when
    companies company operating similar resemble closely same kind business size existing customers customer seller
    foretag bolag som med och att för från inte alla dessa deras verksamma liknande""".split())
_CLIP = 600                 # characters of an angle that are read: an angle is a sentence, and a megabyte is not one


def _signature(angle: str) -> frozenset[str]:
    """The words of ``angle`` that say what it asks for: folded to lower-case without accents, without the frame every
    angle is written in."""
    return frozenset(w for w in _WORD.findall(fold_letters(angle[:_CLIP])) if w not in _FRAME)


def similarity(a: str, b: str) -> float:
    """Jaccard overlap of what two angles ask for, 0 (nothing in common) to 1 (the same question)."""
    left, right = _signature(a), _signature(b)
    if not left and not right:
        return 1.0 if a.strip().casefold() == b.strip().casefold() else 0.0
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def dedupe_angles(new: Sequence[str], asked: Sequence[str], *, threshold: float = 0.6, keep_one: bool = True) -> list[str]:
    """``new`` without an angle that asks what an earlier one (``asked``) or an earlier one of ``new`` already asked, in
    the order given. A wave is never left empty while it had angles (``keep_one``): when every one is a repeat, the one that
    repeats least stays — a caller that has a fallback of its own passes ``keep_one=False``. The result is a subsequence of ``new`` (never longer, nothing invented)."""
    kept: list[str] = []
    least: tuple[float, int] | None = None
    signatures = [_signature(a) for a in asked]
    for index, angle in enumerate(new):
        mine = _signature(angle)
        worst = 0.0
        for other, text in [*zip(signatures, asked), *((_signature(k), k) for k in kept)]:
            if not mine and not other:
                score = 1.0 if angle.strip().casefold() == text.strip().casefold() else 0.0
            else:
                union = mine | other
                score = len(mine & other) / len(union) if union else 0.0
            worst = max(worst, score)
            if worst >= threshold:
                break
        if worst < threshold:
            kept.append(angle)
        elif least is None or worst < least[0]:
            least = (worst, index)
    if keep_one and not kept and least is not None:
        kept.append(new[least[1]])
    return kept


# ── R1: the next wave, aimed at what the last one got wrong ──────────────────────────────────────────────────────────

_MAX_KINDS = 4
# deficit -> (angle families to draw from, in order; keys of ``_SENTENCES`` to tell the search to avoid). A fixed table:
# what is asked is chosen, never written, so nothing a page said can reach it.
_NEXT = {
    "directories_dominate": (("directory", "lookalike", "sector"), ("directory",)),
    "wrong_geography": (("regional", "sector", "lookalike"), ("geography",)),
    "criteria_too_strict": (("sector", "attribute", "lookalike"), ("sector",)),
    "short_of_candidates": (("regional", "sector", "signals"), ()),
    "fit_but_no_owner": (("lookalike", "signals"), ()),
}


@dataclass(frozen=True)
class NextWave:
    kinds: tuple[str, ...] = ()             # angle families (``plan.ANGLE_KINDS``); empty = the wave's own templates
    avoid_extra: tuple[str, ...] = ()       # fixed sentences for the search brief (the keys of ``_SENTENCES``)


def plan_next(diagnosis: Sequence[object]) -> NextWave:
    """The families and corrections the diagnosed deficits call for: the union over the deficits in their order, at most
    ``_MAX_KINDS`` families. No deficit (or none this table knows) gives the empty :class:`NextWave`, which leaves the wave
    to its own templates — exactly the run without the diagnosis."""
    kinds: list[str] = []
    avoid: list[str] = []
    for deficit in diagnosis:
        row = _NEXT.get(getattr(deficit, "kind", ""))
        if row is None:
            continue
        kinds += [k for k in row[0] if k not in kinds]
        avoid += [a for a in row[1] if a not in avoid]
    return NextWave(tuple(kinds[:_MAX_KINDS]), tuple(_SENTENCES[a] for a in avoid))


def merge_avoid(*groups: Sequence[str], limit: int = 3) -> list[str]:
    """The lines of every group, each once, in order, at most ``limit``."""
    return list(dict.fromkeys(line for group in groups for line in group))[:max(0, limit)]
