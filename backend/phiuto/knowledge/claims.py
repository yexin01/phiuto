"""Status is decided HERE, in code, and never by the model.

The model proposes claims (text, the ids of the sources it relied on, an optional verbatim quote and a status of its
own that nothing reads). :func:`grade` gives each one of three statuses from what the :class:`SourceTable` holds:

* ``stated``: a figure an adapter returned this turn; or a verbatim quote of at most 25 words found in text of a
  source on the reviewed registry (tier A, B or C) read this turn; or the same proof against Phiuto's own reviewed
  text (a handbook entry, a pack claim the reviewer read) or the scout's own stated fields.
* ``inferred``: everything else a source stands behind: a search snippet, a stale or capped or link-only source, a
  page off the registry however exact its quote, a pack claim nobody has read.
* ``unknown``: no source the table holds.

A page off the registry can never earn ``stated`` (its tier is ``unreviewed``), so a hostile page found by search
cannot earn the blue mark by quoting its own false claim. Pure: no file, no network, no clock.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from .. import claimcheck, htmltext
from .hygiene import drop_surrogates, normalise_text
from .limits import QUOTE_MAX_WORDS
from .sources import SCOUT_ID, VERIFIED_TIERS, Source, SourceTable, number_words

STATUSES = ("stated", "inferred", "unknown")
# Why a claim got its status: closed codes for counters and tests, never shown, never carrying text.
REASONS = (
    "adapter_figure", "verified_quote", "pack_reviewed", "own_guide", "scout_stated",                    # stated
    "scout_inferred", "unreviewed_source", "capped_source", "stale_source", "snippet_only", "link_only",
    "pack_unread", "no_quote", "quote_failed", "quote_reused", "figure_missing", "no_figure",           # inferred
    "no_source", "figure_in_suggestion",                                                                 # unknown
)
_STRIP = " .,:;\"'"


@dataclass(frozen=True)
class ProposedClaim:
    """What the model returned for one claim. ``status`` is advisory and is never read."""
    text: str
    source_ids: tuple[str, ...] = ()
    quote: str = ""
    status: str = ""


@dataclass(frozen=True)
class Claim:
    """A graded claim. ``quote`` is kept only when it is verbatim in text of a cited source; ``reason`` is server side."""
    text: str
    status: str
    source_ids: tuple[str, ...]
    quote: str
    reason: str


def quote_key(quote: str) -> str:
    """A quote as ``htmltext.grounds_claim`` reads it: normalised, then stripped of the punctuation around it."""
    return htmltext.normalise(quote).strip(_STRIP)


def holds(key: str, norm_text: str) -> bool:
    """Whether the ``quote_key`` ``key`` is EVIDENCE in ``norm_text``: long enough (``htmltext.MIN_QUOTE`` characters,
    ``htmltext.MIN_QUOTE_WORDS`` words) and verbatim."""
    return len(key) >= htmltext.MIN_QUOTE and len(key.split()) >= htmltext.MIN_QUOTE_WORDS and key in norm_text


def grounds_in(quote: str, norm_text: str) -> bool:
    """``htmltext.grounds_claim(quote, text)`` for a ``norm_text`` that is ``htmltext.normalise(text)`` already, so a
    page is normalised once per source and not once per claim. ``tests/test_knowledge_claims.py`` holds the two to
    the same answer over a corpus and the boundary cases; ``htmltext.py`` is not edited."""
    return holds(quote_key(quote), norm_text)


@dataclass(frozen=True)
class _Ctx:
    """What is known about one proposed claim while its sources are judged."""
    text: str
    figures: frozenset[str]    # the digit figures of the claim, as ``claimcheck`` spells them
    words: frozenset[str]      # the number words the claim writes out ("sixty-one", "tolv"): ``sources.number_words``
    quote: str                 # the quote when within the word cap, else ""
    home: Source | None        # the cited source the quote is verbatim in
    quote_reason: str          # why there is no home: no_quote, quote_failed or quote_reused


def _quote_home(quote: str, sources: list[Source], spent: set[str]) -> tuple[Source | None, str]:
    """The cited source a quote is verbatim in, and when there is none, why. Only text we hold can be quoted: a page
    read this turn, Phiuto's own text, the scout's. One quote per page source per answer: a second is ``quote_reused``."""
    if not quote:
        return None, "no_quote"
    key, reused = quote_key(quote), False
    for source in sources:
        if source.kind not in ("page", "pack", "handbook", "scout") or (source.kind == "page" and source.access != "read"):
            continue
        if holds(key, source.norm_text):
            if source.kind == "page" and source.id in spent:
                reused = True
                continue
            return source, ""
    return None, "quote_reused" if reused else "quote_failed"


def _judge_structured(source: Source, ctx: _Ctx) -> tuple[bool, str]:
    """Rule 2: an adapter's facts must hold every figure of the claim, digits and number words alike. A capped or stale
    adapter is never ``stated`` (spec section 11), however well its facts hold the figures."""
    if source.capped:
        return False, "capped_source"
    if source.stale:
        return False, "stale_source"
    if not ctx.figures:
        return False, "no_figure"
    if not all(v.supported for v in claimcheck.check(ctx.text, source.facts, mode="numbers")):
        return False, "figure_missing"
    if not ctx.words <= number_words(htmltext.normalise(" ".join(source.facts))):
        return False, "figure_missing"
    return True, "adapter_figure"


def _judge_scout(source: Source, ctx: _Ctx) -> tuple[bool, str]:
    """Rule 0: stated only by a quote from a field the scout itself marked stated, on figures those fields hold (the
    same figure rule as every other source: a quote of "Fit 82" must not carry "fit 95")."""
    if not (ctx.quote and any(holds(quote_key(ctx.quote), field) for field in source.stated_norms)):
        return False, "scout_inferred"
    if not (ctx.figures <= source.stated_figures and ctx.words <= number_words(" ".join(source.stated_norms))):
        return False, "figure_missing"
    return True, "scout_stated"


def _judge_text(source: Source, ctx: _Ctx) -> tuple[bool, str]:
    """Rule 3: text we hold (a page read this turn, a pack claim, a handbook entry) carries a claim only
    through a verbatim quote of it, and every figure of the claim must stand in that text."""
    if source.kind == "page":
        if source.access != "read":
            return False, "snippet_only"
        if source.tier not in VERIFIED_TIERS:
            return False, "unreviewed_source"   # defence in depth: duplicates _demotes, untestable while it stands
        if source.capped:
            return False, "capped_source"
    if source.stale:
        return False, "stale_source"
    if ctx.home is not source:
        return False, ctx.quote_reason or "quote_failed"        # "" when ANOTHER cited source holds the quote
    if not (ctx.figures <= source.figures and ctx.words <= source.words):
        return False, "figure_missing"
    return True, {"page": "verified_quote", "pack": "pack_reviewed", "handbook": "own_guide"}[source.kind]


def _demotes(source: Source) -> str:
    """A reason when merely CITING this source caps the claim at inferred: today a source off the registry (tier
    ``unreviewed``), and a pack claim whose own review is not ``read``, or that is not ``reviewed`` or is stale."""
    if source.tier == "unreviewed":
        return "unreviewed_source"
    if source.kind == "pack" and (source.review != "read" or source.access != "reviewed" or source.stale):
        return "pack_unread"
    return ""


def _judge(source: Source, ctx: _Ctx) -> tuple[bool, str]:
    """Does this ONE source carry the claim to ``stated``? The reason is the code of the pass or of the first failure."""
    if source.kind == "structured":
        return _judge_structured(source, ctx)
    if source.kind == "scout":
        return _judge_scout(source, ctx)
    if source.kind == "snippet":
        return False, "snippet_only"
    if source.kind == "card":
        return False, "link_only"
    return _judge_text(source, ctx)


def _held_ids(source_ids: tuple[str, ...], table: SourceTable) -> tuple[str, ...]:
    """Rule 1: the ids the table holds, once each, in the order cited. A model-invented id is dropped."""
    return tuple(dict.fromkeys(i for i in source_ids if isinstance(i, str) and i in table))


def _bounded_quote(quote: str) -> tuple[str, bool]:
    """The quote as it will be checked, and whether it was refused for its length (a 26-word quote is no quote)."""
    raw = quote.strip() if isinstance(quote, str) else ""
    if len(raw.split()) > QUOTE_MAX_WORDS:
        return "", True
    return raw, False


def _judge_all(scout: Source | None, ids: tuple[str, ...], sources: list[Source], ctx: _Ctx) -> list[tuple[bool, str]]:
    """Rule 0: when the claim cites the scout it alone is judged, so no outside source can raise it (``_demotes``
    still looks at every cited source, so an unreviewed co-citation lowers it). Keyed on the KIND as well as on the
    id: a ``scout`` source held under any other id is judged by the same rule, never beside the sources it cites."""
    alone = [s for s in sources if s.kind == "scout" and (scout is None or s.id != scout.id)]
    if scout is not None and scout.id in ids:
        alone.insert(0, scout)
    return [_judge(s, ctx) for s in (alone or sources)]


def _grade_one(p: ProposedClaim, table: SourceTable, scout: Source | None, spent: set[str]) -> Claim:
    """One claim through the rules of :func:`grade`: held ids, the quote's home (a page's one quote is ``spent`` here),
    each cited source judged, then ``stated`` only if one passed and none demotes; ``inferred`` with a reason otherwise."""
    ids = _held_ids(p.source_ids, table)                                                          # rule 1
    sources = [table[i] for i in ids]
    if not sources:
        return Claim(p.text, "unknown", (), "", "no_source")                                      # rule 6
    quote, over_cap = _bounded_quote(p.quote)
    home, why = _quote_home(quote, sources, spent)
    if home is not None and home.kind == "page":
        spent.add(home.id)
    ctx = _Ctx(p.text, frozenset(claimcheck.numbers(p.text)), number_words(htmltext.normalise(p.text)),
               quote, home, "quote_failed" if over_cap else why)
    judged = _judge_all(scout, ids, sources, ctx)
    passed = [reason for ok, reason in judged if ok]
    demoted = next((reason for reason in map(_demotes, sources) if reason), "")
    if any(s.kind == "page" and s.tier not in VERIFIED_TIERS for s in sources):
        passed = []             # defence in depth: duplicates _demotes (rule 4), untestable while _demotes stands
    kept = normalise_text(drop_surrogates(quote)).strip() if home is not None else ""
    if passed and not demoted:
        return Claim(p.text, "stated", ids, kept, passed[0])
    return Claim(p.text, "inferred", ids, kept, demoted or judged[0][1])


def grade(proposed: Iterable[ProposedClaim], table: SourceTable, scout: Source | None = None) -> list[Claim]:
    """Grade every proposed claim against ``table``, in order. First match wins:

    0. The claim cites ``own:scout``: ``stated`` only if its quote is verbatim in a scout field the scout itself marked
       stated; otherwise ``inferred``. ``scout`` defaults to the table's ``own:scout`` source.
    1. Ids the table does not hold are dropped (a model-invented id). None left: ``unknown``.
    2. A cited ``structured`` source whose facts support every figure of the claim: ``stated``.
    3. A cited ``page`` read this turn, tier A, B or C, not stale, not capped, with a quote of at most 25 words that is
       verbatim in it (one quote per page per answer) and every figure of the claim in its text: ``stated``.
       Phiuto's own reviewed text (a pack claim the reviewer read, a handbook entry) is held to the same quote proof.
    4. Anything else a source stands behind: ``inferred``, and so is a claim that cites ANY ``unreviewed`` source.

    ``table.mark_cited`` is called with the ids that survive. Returns a list (the contract BE0 reads)."""
    scout = scout if scout is not None else table.get(SCOUT_ID)
    spent: set[str] = set()
    out = [_grade_one(p, table, scout, spent) for p in proposed]
    table.mark_cited(i for claim in out for i in claim.source_ids)
    return out


_FIGURE = re.compile(r"\d{2,}|\d[.,]\d|%|\b(?:hundred|thousand|million|billion|trillion|dozen|hundra|tusen|miljon|miljard|dussin)")


def vet_suggestions(suggestions: Iterable[str]) -> tuple[tuple[str, ...], list[Claim]]:
    """Suggestions are short next steps and are not graded. One that holds a figure of two digits or more, a decimal, a
    percent sign or a magnitude word ("a hundred", "tusen") is a claim in disguise: it moves to the claims as
    ``unknown``. Returns the suggestions that stay and the claims that moved."""
    kept: list[str] = []
    moved: list[Claim] = []
    for raw in suggestions:
        text = " ".join(normalise_text(drop_surrogates(raw)).split())    # a non-string is "" in both helpers
        if not text:
            continue
        if _FIGURE.search(htmltext.normalise(text)):
            moved.append(Claim(text, "unknown", (), "", "figure_in_suggestion"))
        else:
            kept.append(text)
    return tuple(kept), moved
