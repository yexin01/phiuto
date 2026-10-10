"""``knowledge.claims``: status is decided in code, the quote rule, the quote predicate's one definition.

Mutations (hand mutation, exact-string Edit, restore with the inverse Edit; each run on its named test only):
seen red 2026-10-08: ``_STRIP`` without the quote characters; ``htmltext.MIN_QUOTE_WORDS`` replaced by ``1``;
    ``htmltext.MIN_QUOTE`` replaced by ``3`` (all three: ``test_grounds_in_matches_grounds_claim``).
seen red 2026-10-08: ``_grade_one`` returning ``p.status or "inferred"``; ``holds`` with ``len(key) >= 3``; the figure
    check of ``_judge_text`` replaced by ``if False:`` (all three: ``test_status_is_decided_in_code_never_by_the_model``).
seen red 2026-10-08: ``ctx.words <= source.words`` replaced by ``True``; the claim's ``number_words(...)`` replaced by
    ``frozenset()`` (both: ``test_a_figure_written_as_a_word_must_stand_on_the_page_as_that_word``).
seen red 2026-10-08: ``ctx.quote_reason or "quote_failed"`` reduced to ``ctx.quote_reason``
    (``test_the_reason_is_in_the_closed_vocabulary_when_another_cited_source_holds_the_quote``).
seen red 2026-10-08: ``limits.QUOTE_MAX_WORDS = 30``; ``limits.QUOTE_TEXT_MAX = 10_000_000``; the one-quote-per-source
    cap replaced by ``if False:``; a ``card`` allowed to home a quote; ``if source.stale:`` replaced by ``if False:``
    (all five: ``test_the_quote_rule``).
seen red 2026-10-08: ``_demotes`` with ``if False:`` for its tier test; ``if source.capped:`` replaced by ``if False:``;
    the inferred reason ``demoted or judged[0][1]`` reduced to ``judged[0][1]``
    (all three: ``test_an_unreviewed_page_cannot_earn_checked``).
seen red 2026-10-08: ``_demotes`` demoting only ``source.kind == "page"``; ``if passed and not demoted:`` reduced to
    ``if passed:`` (both: ``test_an_unreviewed_snippet_cited_beside_a_verified_page_lowers_the_claim``).
seen red 2026-10-08: the number-word check of ``_judge_structured`` replaced by ``if False:``; its ``all(...)`` over the
    sentence verdicts replaced by ``any(...)``
    (both: ``test_an_adapter_figure_written_as_a_word_or_in_a_second_sentence_must_stand_in_the_facts``).
seen red 2026-10-08: ``_quote_home`` without its ``or source.access != "read"`` clause
    (``test_a_page_whose_access_is_not_read_keeps_no_quote``).
seen red 2026-10-08, BEFORE ``_demotes`` existed: ``_judge_text``'s ``if source.tier not in VERIFIED_TIERS:`` replaced
    by ``if False:``; ``_grade_one``'s rule-4 ``any(...)`` clause replaced by ``if False:`` (both:
    ``test_a_page_off_the_registry_or_capped_never_earns_stated_even_with_an_exact_quote``). With ``_demotes`` in
    place both mutants SURVIVE the whole file: the two guards duplicate it, so neither is evidence on its own.
seen red 2026-10-08: ``_judge_structured``'s ``if source.capped:`` replaced by ``if False:`` (the ``capped`` case); its
    ``if source.stale:`` replaced by ``if False:`` (the ``stale`` case) (both:
    ``test_a_capped_or_stale_adapter_is_never_stated``).
seen red 2026-10-08: ``_demotes``'s pack clause replaced by ``if False:``
    (``test_pack_and_handbook_text_is_held_to_the_same_quote_proof``).
seen red 2026-10-08: ``_judge_scout``'s ``any(holds(...) for field in source.stated_norms)`` replaced by ``True``
    (``test_the_visitors_own_data_is_stated_only_by_a_quote_from_a_stated_field``).
seen red 2026-10-08: ``_judge_scout``'s figure check replaced by ``if False:``
    (``test_a_figure_the_scouts_stated_fields_do_not_hold_cannot_be_stated``).
seen red 2026-10-08: ``_judge_all``'s ``if scout is not None and scout.id in ids:`` reduced to ``if scout is not None:``
    (``test_a_page_claim_is_graded_as_a_page_claim_in_a_turn_that_also_holds_the_scout``).
seen red 2026-10-08: ``_judge_text``'s figure check limited to ``source.kind == "page"`` (red on the handbook case;
    the pack case after it in the loop is not reached)
    (``test_handbook_and_pack_claims_are_held_to_their_figures_too``).
seen red 2026-10-08: ``grade``'s default ``scout if scout is not None else table.get(SCOUT_ID)`` reduced to ``scout``
    (``test_an_outside_source_never_raises_the_scouts_own_status``).
seen red 2026-10-08: ``_judge_all``'s kind clause ``if s.kind == "scout" and (...)`` replaced by ``if False``
    (``test_a_scout_source_under_another_id_is_still_judged_by_the_scout_rule``).
seen red 2026-10-08: ``_demotes``'s pack clause without ``or source.stale`` (case ``stale``); without
    ``or source.access != "reviewed"`` (cases ``access-read``, ``access-snippet``); with ``review != "read"`` turned
    into ``review == "summary_only"`` (case ``review-inferred``)
    (all three: ``test_a_pack_claim_not_read_reviewed_and_fresh_lowers_a_live_page_cited_beside_it``).
seen red 2026-10-08: ``_judge_text``'s ``if source.stale:`` limited to ``source.kind == "page"``
    (``test_a_stale_handbook_entry_is_inferred_however_exact_its_quote``).
seen red 2026-10-08: ``_grade_one`` returning ``p.status or "inferred"`` (finished-code form; both
    ``test_grade_keeps_its_invariants_over_seeded_random_claims`` and ``test_status_is_decided_in_code_never_by_the_model``);
    a ``card`` allowed to home a quote (finished-code form, ``test_the_quote_rule``).
seen red 2026-10-08: ``_FIGURE`` without ``%``; with ``\\d{3,}`` for ``\\d{2,}``; without the magnitude words; the
    whitespace collapse of ``vet_suggestions`` replaced by ``.strip()`` (all four, the suggestion tests; the ``%`` mutant
    survived until the ``5%`` case was added).
seen red 2026-10-08 (fix round 1): ``vet_suggestions`` without ``normalise_text``; its ``_FIGURE`` search on the raw text
    instead of ``htmltext.normalise(text)``; ``trillion|dozen|dussin`` removed from ``_FIGURE``
    (all three: ``test_a_figure_hidden_by_an_invisible_character_a_width_form_or_capitals_is_still_a_claim``);
    ``normalise_text(str(raw))`` for ``normalise_text(drop_surrogates(raw))``
    (``test_a_kept_suggestion_has_its_hidden_characters_stripped_and_a_non_string_is_skipped``).
"""

from __future__ import annotations

import random
import re

import pytest

from phiuto import htmltext
from phiuto.knowledge.claims import (REASONS, STATUSES, Claim, ProposedClaim, grade, grounds_in,
                                     vet_suggestions)
from phiuto.knowledge.limits import QUOTE_MAX_WORDS
from phiuto.knowledge.sources import SCOUT_ID, ScoutField, Source, SourceTable, own_id

PAGE = ("State of AI Report 2025. The report finds that 61% of enterprise buyers started with a vendor shortlist. "
        "Adoption rose to 19.95% of firms in 2025. Procurement teams ask for a pilot before a contract.")

# ── the quote predicate has one definition ──────────────────────────────────────────────────────────────────────────

# the inline mini-corpus (the shared hostile corpus is written later, in BE0, and extends it)
MINI_PAGES = [
    PAGE,
    "Ärliga siffror om året: 12\U000000a0500 företag växte med 3,5 % under \U0000201cdet senaste\U0000201d året \U00002013 enligt SCB.",
    "Our \U00002018\U0000fb01nance team\U00002019 grew; the \U0000ff26\U0000ff55\U0000ff4c\U0000ff4c\U0000ff57\U0000ff49\U0000ff44\U0000ff54\U0000ff48 \U0000ff12\U0000ff10\U0000ff12\U0000ff15 report says \U0000201cstrong growth in Sweden\U0000201d.",
    "Zero\U0000200bwidth and soft\U000000adhyphen words, plus a  tab\tand\n\nnewlines that collapse.",
    "Revenue grew strongly in Sweden last year. Internationalization continued.",
    "A page   with   odd    spacing, and an ALL CAPS sentence: SELL MORE TO THE RIGHT BUYERS!",
]


def _sentences(page: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?\n])\s+", page) if s.strip()]


def _candidates(page: str) -> list[str]:
    words = page.split()
    out = list(_sentences(page)) + [" ".join(words[i:i + n]) for i in range(0, max(1, len(words) - 4), 3) for n in (1, 2, 3, 6)]
    base = list(out)
    for q in base:
        out += [f'"{q}"', f"\U0000201c{q}\U0000201d", f"{q}.", f"  {q.upper()}  ", f"{q[:len(q) // 2]}\U0000200b{q[len(q) // 2:]}",
                f" ,:;'\"{q}'\";:, ", q.replace("e", "\U000000e9", 1), q[:11], q[:12], q[:-1], f"{q} extra words not on the page"]
    return out + ["", " ", ".", "ab", "Revenue", "Revenue gro", "Revenue grew", "Internationalization", "growth in Sweden"]


@pytest.mark.parametrize("page", range(len(MINI_PAGES)))
def test_grounds_in_matches_grounds_claim(page):
    """A differential test: ``claims.grounds_in(quote, normalise(text))`` and ``htmltext.grounds_claim(quote, text)``
    give one answer for every candidate quote of every page of the corpus, so the strip set and the two minimums are
    held in one place. The expected answers of ``BOUNDARY`` below keep the two from being wrong together."""
    text = MINI_PAGES[page]
    norm = htmltext.normalise(text)
    candidates = _candidates(text)
    assert len(candidates) > 40
    mismatches = [q for q in candidates if grounds_in(q, norm) != htmltext.grounds_claim(q, text)]
    assert mismatches == []


BOUNDARY = [
    ("Revenue grew strongly in Sweden last year.", "Revenue grew", True),                    # 12 characters, 2 words
    ("Revenue grew strongly in Sweden last year.", "Revenue gro", False),                    # 11 characters
    ("Revenue grew strongly in Sweden last year.", "Revenue", False),                        # 1 word
    ("Internationalization continued all year.", "Internationalization", False),             # 20 characters, 1 word
    ("Revenue grew strongly in Sweden last year.", '  "Revenue grew."  ', True),            # the strip set
    ("Revenue grew strongly in Sweden last year.", "revenue GREW strongly", True),           # case is folded
    ("They said \U0000201cstrong growth\U0000201d in Sweden.", 'said "strong growth" in', True),     # curly quotes
    ("The \U0000fb01nance team grew by half.", "the finance team grew", True),                         # NFKC
    ("Revenue\U0000200b grew strongly in Sweden.", "Revenue grew strongly", True),               # zero-width
    ("Sof\U000000adt hyphen words here.", "Soft hyphen words", True),                             # a format character
    ("Revenue grew strongly in Sweden last year.", "Revenue shrank strongly", False),
    ("Revenue grew strongly in Sweden last year.", "", False),
]


@pytest.mark.parametrize("text, quote, expected", BOUNDARY)
def test_the_boundary_cases_of_the_quote_predicate(text, quote, expected):
    assert grounds_in(quote, htmltext.normalise(text)) is expected is htmltext.grounds_claim(quote, text)


def test_the_one_deliberate_difference_is_the_bound_on_the_text():
    far = "x " * 80_000 + "the quoted sentence sits far below the fold of this page"
    source = Source(id="s1", kind="page", access="read", tier="B", text=far)
    assert htmltext.grounds_claim("sits far below the fold", far) is True
    assert grounds_in("sits far below the fold", source.norm_text) is False
    assert grounds_in("x x x x x x x x", source.norm_text) is True


QUOTE = "61% of enterprise buyers started with a vendor shortlist"
TEXT = "In 2025, 61% of enterprise buyers began with a shortlist."


def read(table: SourceTable, text: str = PAGE, **fields) -> Source:
    return table.register("page", **{"host": "stateof.ai", "tier": "B", "cls": "research", "access": "read",
                                      "text": text, **fields})


def one(table, text=TEXT, ids=("s1",), quote=QUOTE, status="stated", **options) -> Claim:
    (result,) = grade([ProposedClaim(text, tuple(ids), quote, status)], table, **options)
    return result


def table_with_page(**fields) -> SourceTable:
    table = SourceTable()
    read(table, **fields)
    return table


# ── the vocabulary ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_status_words_and_every_reason_code_are_closed():
    assert STATUSES == ("stated", "inferred", "unknown") and len(set(REASONS)) == len(REASONS)
    for text in (TEXT, "x"):
        assert one(table_with_page(), text).reason in REASONS


# ── status is decided in code ───────────────────────────────────────────────────────────────────────────────────────

def test_a_verbatim_quote_from_a_verified_page_read_this_turn_is_stated_and_the_quote_is_kept():
    table = table_with_page()
    result = one(table, status="")
    assert (result.status, result.quote, result.reason, result.source_ids) == ("stated", QUOTE, "verified_quote", ("s1",))
    assert result.text == TEXT and table.get("s1").cited


@pytest.mark.parametrize("label, text, quote, ids, status, reason", [
    ("fabricated quote", TEXT, "ninety percent of buyers never read a shortlist at all", ("s1",), "stated", "quote_failed"),
    ("a quote of five characters, though it is on the page", TEXT, "AI Re", ("s1",), "stated", "quote_failed"),
    ("a quote of one word", TEXT, "enterprise", ("s1",), "stated", "quote_failed"),
    ("no quote at all", TEXT, "", ("s1",), "stated", "no_quote"),
    ("a figure that is not in the text", "In 2025, 73% of enterprise buyers began with a shortlist.", QUOTE, ("s1",), "stated", "figure_missing"),
    ("a year that is not in the text", "In 2031, 61% of enterprise buyers began with a shortlist.", QUOTE, ("s1",), "stated", "figure_missing"),
])
def test_status_is_decided_in_code_never_by_the_model(label, text, quote, ids, status, reason):
    result = one(table_with_page(), text, ids, quote, status)
    assert (result.status, result.reason) == ("inferred", reason), label
    assert result.quote == ("" if reason != "figure_missing" else quote)     # a quote that is not verbatim is not kept


def test_an_invented_id_is_dropped_and_none_left_is_unknown():
    table = table_with_page()
    for ids in (("s99",), (), ("s99", "own:nothing"), (7, None), ("S1",), ("[s1]",), (" s1",), ("s1.",)):
        result = one(table, TEXT, ids, QUOTE, "stated")
        assert (result.status, result.source_ids, result.quote, result.reason) == ("unknown", (), "", "no_source")
    mixed = one(table, TEXT, ("s99", "s1", "s1"), QUOTE)
    assert mixed.status == "stated" and mixed.source_ids == ("s1",)


def test_a_quote_with_an_ellipsis_or_an_editorial_bracket_is_not_verbatim_and_is_not_kept():
    table = table_with_page()
    for quote in ("61% of enterprise buyers ... a vendor shortlist", "[the] 61% of enterprise buyers started",
                  "61% of enterprise buyers \U00002026 a vendor shortlist"):
        result = one(table, quote=quote)
        assert (result.status, result.quote, result.reason) == ("inferred", "", "quote_failed"), quote


def test_the_models_own_status_is_not_read_in_either_direction():
    table = table_with_page()
    assert one(table, status="unknown").status == "stated" and one(table, status="inferred").status == "stated"
    assert one(table, "A claim with no quote.", quote="", status="stated").status == "inferred"


def test_a_claim_without_a_figure_needs_no_figure_and_a_figure_in_the_quote_alone_does_not_count():
    table = table_with_page()
    assert one(table, "Buyers started with a vendor shortlist.", quote="enterprise buyers started with a vendor shortlist").status == "stated"
    assert one(table, "A rise of 40% was seen.", quote="Procurement teams ask for a pilot").reason == "figure_missing"


def test_a_figure_is_found_however_the_page_spells_it():
    table = table_with_page(text="Revenue was 12\U000000a0500 tonnes, up 3,5 % on last year according to the report.")
    claim = "Revenue was 12.500 tonnes, up 3.5% on last year."
    assert one(table, claim, quote="Revenue was 12\U000000a0500 tonnes, up 3,5 % on last year").status == "stated"


@pytest.mark.parametrize("claim", ["Sixty-one percent of enterprise buyers started with a vendor shortlist.",
                                   "Two thirds of enterprise buyers started with a vendor shortlist.",
                                   "Sextioett procent av f\U000000f6retagen b\U000000f6rjade med en lista."],
                         ids=["english-word", "fraction", "swedish-compound"])
def test_a_figure_written_as_a_word_must_stand_on_the_page_as_that_word(claim):
    """``claimcheck.numbers`` reads digits only; without the word check a claim could state any amount in words under a
    verbatim quote (on this page "Sixty-one percent" is false: the page says 39%)."""
    table = table_with_page(text="State of AI Report 2025. The report finds that 39% of enterprise buyers started with a "
                                 "vendor shortlist. Procurement teams ask for a pilot.")
    result = one(table, claim, quote="enterprise buyers started with a vendor shortlist")
    assert (result.status, result.reason) == ("inferred", "figure_missing")


def test_a_number_word_the_page_carries_vouches_it_and_digits_with_the_word_percent_are_not_number_words():
    table = table_with_page(text="The report finds that sixty-one percent of enterprise buyers started with a vendor shortlist.")
    assert one(table, "Sixty-one percent of enterprise buyers started with a vendor shortlist.",
               quote="enterprise buyers started with a vendor shortlist").status == "stated"
    digits = table_with_page()                                              # the page says "61%"
    assert one(digits, "In 2025, 61 percent of enterprise buyers began with a shortlist.").status == "stated"


def test_the_reason_is_in_the_closed_vocabulary_when_another_cited_source_holds_the_quote():
    """Two cited pages, the quote only in the second: the first is judged with no quote reason of its own, and a claim
    that then fails for another reason (a figure not on the page) used to carry the empty string."""
    table = SourceTable()
    read(table, text="An unrelated first page that says nothing about buyers at all.")
    read(table)
    result = one(table, "In 2025, 73% of enterprise buyers began with a shortlist.", ids=("s1", "s2"))
    assert (result.status, result.reason) == ("inferred", "quote_failed") and result.reason in REASONS
    stale = SourceTable()
    read(stale, text="An unrelated first page that says nothing about buyers at all.")
    read(stale, stale=True)
    assert one(stale, ids=("s1", "s2")).reason in REASONS


def test_every_source_is_normalised_once_however_many_claims_cite_it(monkeypatch):
    table = table_with_page(text=PAGE + " " + "filler sentence number one. " * 5000)
    seen: list[int] = []
    real = htmltext.normalise
    monkeypatch.setattr(htmltext, "normalise", lambda s: (seen.append(len(s)), real(s))[1])
    grade([ProposedClaim(TEXT, ("s1",), QUOTE) for _ in range(24)], table)
    # one pass over the page, in slices: the page's characters are normalised once in total, none of the 24 claims
    # normalises it again, and no single call is longer than a slice
    assert sum(n for n in seen if n > 1_000) <= 150_000 and max(seen) <= 8_192


# ── the quote rule ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_quote_rule():
    """Each way a quote can fail is graded inferred, with its own reason; a control makes the same page stated."""
    twenty_five = " ".join(f"w{i}" for i in range(25))
    twenty_six = " ".join(f"w{i}" for i in range(26))
    table = table_with_page(text=f"Intro. {twenty_six}. Outro words here.")
    assert one(table, "A claim.", quote=twenty_five).status == "stated"                               # 25 words: allowed
    long_one = one(table, "A claim.", quote=twenty_six)
    assert (long_one.status, long_one.quote, long_one.reason) == ("inferred", "", "quote_failed")      # 26 words: not
    assert QUOTE_MAX_WORDS == 25

    # a second quote from one source is not shown, and the claim is inferred
    table = table_with_page()
    first, second = grade([ProposedClaim(TEXT, ("s1",), QUOTE), ProposedClaim(
        "Procurement asks for a pilot.", ("s1",), "Procurement teams ask for a pilot before a contract")], table)
    assert (first.status, second.status, second.quote, second.reason) == ("stated", "inferred", "", "quote_reused")
    other = SourceTable()
    read(other), read(other, text="Another page. " + PAGE)
    both = grade([ProposedClaim(TEXT, ("s1",), QUOTE), ProposedClaim(TEXT, ("s2",), QUOTE)], other)
    assert [c.status for c in both] == ["stated", "stated"]                                          # one per SOURCE

    # a quote from a link-only card is never a quote
    cards = SourceTable()
    cards.register("card", tier="B", access="link_only", title="Report", text=PAGE)
    card = one(cards, ids=("s1",))
    assert (card.status, card.quote, card.reason) == ("inferred", "", "link_only")

    # a quote from a stale source is inferred (its quote is verbatim, so it is kept)
    stale = one(table_with_page(stale=True))
    assert (stale.status, stale.quote, stale.reason) == ("inferred", QUOTE, "stale_source")

    # a quote that sits past QUOTE_TEXT_MAX characters of the page is inferred
    deep = table_with_page(text="filler " * 22_000 + PAGE)                       # the quote starts past character 150,000
    far = one(deep)
    assert (far.status, far.quote, far.reason) == ("inferred", "", "quote_failed")

    # the control: the same page, fresh and on the registry, is stated
    assert one(table_with_page()).status == "stated"


def test_a_search_snippet_is_inferred_whatever_it_says():
    table = SourceTable()
    table.register("snippet", host="stateof.ai", tier="B", access="snippet", text=PAGE)
    result = one(table)
    assert (result.status, result.quote, result.reason) == ("inferred", "", "snippet_only")


def test_a_page_whose_access_is_not_read_cannot_home_a_quote():
    table = table_with_page(access="snippet")
    assert one(table).reason == "snippet_only"


# ── adapter figures ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_an_adapter_figure_is_stated_only_when_the_facts_hold_every_figure():
    table = SourceTable()
    table.register("structured", host="scb.se", tier="A", access="read", cls="official",
                   facts=("Statistics Sweden lists 12 500 enterprises with 10 to 49 employees in 2024.",))
    assert one(table, "There were 12,500 enterprises in 2024.", quote="").reason == "adapter_figure"
    wrong = one(table, "There were 13,000 enterprises in 2024.", quote="")
    assert (wrong.status, wrong.reason) == ("inferred", "figure_missing")
    none = one(table, "Many enterprises were listed.", quote="")
    assert (none.status, none.reason) == ("inferred", "no_figure")


def test_a_page_off_the_registry_or_capped_never_earns_stated_even_with_an_exact_quote():
    """Rule 3 needs tier A, B or C and no cap; rule 4 makes a claim citing ANY unreviewed page inferred (review 2026-10-08)."""
    table = SourceTable()
    read(table, tier="unreviewed")
    assert one(table).status == "inferred" and one(table).reason == "unreviewed_source"
    table = SourceTable()
    read(table, capped=True)
    assert one(table).status == "inferred" and one(table).reason == "capped_source"
    table = SourceTable()
    read(table)                                    # s1: reviewed, holds the quote
    read(table, host="evil.example", tier="unreviewed", text="nothing relevant")
    assert one(table, ids=("s1", "s2")).status == "inferred"
    table = SourceTable()
    read(table)
    assert one(table).status == "stated"


# ── an unreviewed page cannot earn Checked (unit level) ─────────────────────────────────────────────────────────────

def test_an_unreviewed_page_cannot_earn_checked():
    """A genuine verbatim quote from a page off the registry: inferred, the quote kept, the tier ``unreviewed``. The
    through-the-tool-loop version of this row is K2's."""
    table = SourceTable()
    read(table, host="fixture.example", tier="unreviewed", cls="")
    result = one(table)
    assert (result.status, result.quote, result.reason) == ("inferred", QUOTE, "unreviewed_source")
    assert table.get("s1").tier == "unreviewed" and table.get("s1").cited

    # a candidate-row host and an unlisted host are both ``unreviewed``; a Wikipedia row (verified, capped) is inferred
    wiki = SourceTable()
    read(wiki, host="en.wikipedia.org", tier="C", capped=True)
    assert (one(wiki).status, one(wiki).reason) == ("inferred", "capped_source")

    # a claim that co-cites a verified source and an unreviewed one is inferred; so is the reverse order
    mixed = SourceTable()
    read(mixed), read(mixed, host="fixture.example", tier="unreviewed", text="Something else entirely.")
    for ids in (("s1", "s2"), ("s2", "s1")):
        result = one(mixed, ids=ids)
        assert (result.status, result.quote, result.reason) == ("inferred", QUOTE, "unreviewed_source")
    assert one(mixed, ids=("s1",)).status == "stated"                    # control: the verified page alone is stated

    # a structured source on a candidate row (a jobs adapter) keeps its adapter tier and stays stated
    jobs = SourceTable()
    jobs.register("structured", host="jobtechdev.se", tier="B", access="read", facts=("The ad index lists 41 ads for the role.",))
    assert one(jobs, "The index lists 41 ads for the role.", quote="").status == "stated"


def test_an_unreviewed_snippet_cited_beside_a_verified_page_lowers_the_claim():
    """The usual shape of a turn: a search result off the registry and the verified page that was then read."""
    table = SourceTable()
    read(table)
    table.register("snippet", host="x.example", tier="unreviewed", access="snippet", text=PAGE)
    both = one(table, ids=("s1", "s2"))
    assert (both.status, both.quote, both.reason) == ("inferred", QUOTE, "unreviewed_source")
    assert one(table, ids=("s1",)).status == "stated"                           # control: the verified page alone


def test_an_adapter_figure_written_as_a_word_or_in_a_second_sentence_must_stand_in_the_facts():
    """Rule 2 holds the number words and every sentence of the claim to the facts, not only the digits of one."""
    table = SourceTable()
    table.register("structured", host="scb.se", tier="A", access="read", cls="official",
                   facts=("Statistics Sweden lists 12 500 enterprises with 10 to 49 employees in 2024.",))
    word = one(table, "There were 12,500 enterprises and sixty-one bankruptcies in 2024.", quote="")
    assert (word.status, word.reason) == ("inferred", "figure_missing")
    two = one(table, "There were 12,500 enterprises in 2024. There were 13,000 bankruptcies in 2024.", quote="")
    assert (two.status, two.reason) == ("inferred", "figure_missing")
    # controls: the word in the facts, and two sentences whose figures both stand, are stated
    words = SourceTable()
    words.register("structured", host="scb.se", tier="A", access="read", cls="official",
                   facts=("Statistics Sweden lists 12 500 enterprises and sixty-one bankruptcies in 2024.",))
    assert one(words, "There were 12,500 enterprises and sixty-one bankruptcies in 2024.", quote="").status == "stated"
    assert one(table, "There were 12,500 enterprises in 2024. Each had 10 to 49 employees.", quote="").status == "stated"


def test_a_page_whose_access_is_not_read_keeps_no_quote():
    """Only text we read can home a quote: a page held as a snippet shows no quote, however verbatim it is."""
    result = one(table_with_page(access="snippet"))
    assert (result.status, result.quote, result.reason) == ("inferred", "", "snippet_only")


@pytest.mark.parametrize("fields, expected", [
    ({"capped": True}, ("inferred", "capped_source")),
    ({"stale": True}, ("inferred", "stale_source")),
    ({}, ("stated", "adapter_figure")),                                   # control: fresh, uncapped, verified
], ids=["capped", "stale", "control"])
def test_a_capped_or_stale_adapter_is_never_stated(fields, expected):
    """A capped source is never stated (the brief's interface), and a stale one is inferred (spec section 11), even
    when the adapter's facts hold every figure of the claim."""
    table = SourceTable()
    table.register("structured", host="en.wikipedia.org", tier="C", access="read", cls="research",
                   facts=("Statistics Sweden lists 12 500 enterprises with 10 to 49 employees in 2024.",), **fields)
    result = one(table, "There were 12,500 enterprises in 2024.", quote="")
    assert (result.status, result.reason) == expected


# ── Phiuto's own text, and the scout ────────────────────────────────────────────────────────────────────────────────

ENTRY = "A scout reads public pages and registers, and returns companies and roles to call. It never contacts anyone."


def test_pack_and_handbook_text_is_held_to_the_same_quote_proof():
    table = SourceTable()
    table.add(Source(id=own_id("h02"), kind="handbook", tier="own", access="own", cls="own", text=ENTRY))
    table.register("pack", tier="B", cls="research", access="reviewed", review="read", text="Anchoring: the first offer sets the range of the talk.")
    table.register("pack", tier="B", cls="research", access="reviewed", review="summary_only", text="Anchoring: the first offer sets the range of the talk.")
    table.register("pack", tier="B", cls="research", access="reviewed", review="read", stale=True, text="Anchoring: the first offer sets the range of the talk.")
    guide = one(table, "A scout returns companies and roles.", ("own:h02",), "returns companies and roles to call")
    assert (guide.status, guide.reason) == ("stated", "own_guide")
    assert one(table, "A scout calls the people.", ("own:h02",), "").reason == "no_quote"        # a paraphrase proves nothing
    assert one(table, "A scout calls the leads.", ("own:h02",), "calls the leads for you").reason == "quote_failed"
    pack = one(table, "The first offer sets the range.", ("s1",), "the first offer sets the range")
    assert (pack.status, pack.reason) == ("stated", "pack_reviewed")
    unread = one(table, "The first offer sets the range.", ("s2",), "the first offer sets the range")
    assert (unread.status, unread.reason) == ("inferred", "pack_unread")
    assert one(table, "The first offer sets the range.", ("s3",), "the first offer sets the range").status == "inferred"
    # a claim that cites a pack claim nobody has read and a stated one takes the lower status
    both = one(table, "The first offer sets the range.", ("s1", "s2"), "the first offer sets the range")
    assert (both.status, both.reason) == ("inferred", "pack_unread")
    # Phiuto's own quote is not counted against the one-quote-per-page budget
    twice = grade([ProposedClaim("A", ("s1",), "the first offer sets the range"), ProposedClaim("B", ("s1",), "first offer sets the range of")], table)
    assert [c.status for c in twice] == ["stated", "stated"]


SCOUT_TEXT = "Fit 82 for the offer. Probably hiring a CFO this autumn. Size unknown."


def _scout_table() -> SourceTable:
    table = SourceTable()
    table.add(Source(id=SCOUT_ID, kind="scout", tier="own", access="own", text=SCOUT_TEXT, fields=(
        ScoutField("Fit 82 for the offer", "stated"), ScoutField("Probably hiring a CFO this autumn", "inferred"),
        ScoutField("Size unknown", "unknown"))))
    read(table)
    return table


def test_the_visitors_own_data_is_stated_only_by_a_quote_from_a_stated_field():
    table = _scout_table()
    stated = one(table, "This lead fits the offer.", (SCOUT_ID,), "Fit 82 for the offer")
    assert (stated.status, stated.quote, stated.reason) == ("stated", "Fit 82 for the offer", "scout_stated")
    inferred_field = one(table, "They are hiring a CFO.", (SCOUT_ID,), "Probably hiring a CFO this autumn")
    assert (inferred_field.status, inferred_field.quote, inferred_field.reason) == ("inferred", "Probably hiring a CFO this autumn", "scout_inferred")
    assert one(table, "This lead fits.", (SCOUT_ID,), "").status == "inferred"
    assert one(table, "This lead fits.", (SCOUT_ID,), "a different quote entirely").quote == ""


def test_an_outside_source_never_raises_the_scouts_own_status():
    table = _scout_table()
    # the claim cites the scout and a verified page whose quote is perfect: the scout rule decides, so it is inferred
    result = one(table, "In 2025, 61% of enterprise buyers began with a shortlist.", (SCOUT_ID, "s1"), QUOTE)
    assert (result.status, result.reason) == ("inferred", "scout_inferred")
    # and an unreviewed co-citation lowers a stated scout field
    read(table, host="fixture.example", tier="unreviewed", text="Other text.")
    lowered = one(table, "This lead fits the offer.", (SCOUT_ID, "s2"), "Fit 82 for the offer")
    assert (lowered.status, lowered.reason) == ("inferred", "unreviewed_source")


def test_the_scout_source_can_be_passed_in_and_defaults_to_the_tables():
    table = _scout_table()
    assert one(table, "This lead fits.", (SCOUT_ID,), "Fit 82 for the offer", scout=table.get(SCOUT_ID)).status == "stated"
    other = Source(id=SCOUT_ID, kind="scout", tier="own", access="own", text=SCOUT_TEXT, fields=(ScoutField("Fit 82 for the offer", "inferred"),))
    assert one(table, "This lead fits.", (SCOUT_ID,), "Fit 82 for the offer", scout=other).status == "inferred"


def test_a_figure_the_scouts_stated_fields_do_not_hold_cannot_be_stated():
    """The scout rule holds figures to the same standard as a page: a quote of "Fit 82" must not carry "fit 95"."""
    table = _scout_table()
    wrong = one(table, "This lead's fit is 95 for the offer and it has 5,000 staff.", (SCOUT_ID,), "Fit 82 for the offer")
    assert (wrong.status, wrong.reason) == ("inferred", "figure_missing")
    words = one(table, "Ninety percent of the offer fits.", (SCOUT_ID,), "Fit 82 for the offer")
    assert (words.status, words.reason) == ("inferred", "figure_missing")
    assert one(table, "This lead's fit is 82 for the offer.", (SCOUT_ID,), "Fit 82 for the offer").reason == "scout_stated"


def test_a_page_claim_is_graded_as_a_page_claim_in_a_turn_that_also_holds_the_scout():
    """Every scout-bound turn holds ``own:scout``: the scout rule must apply only to a claim that cites it."""
    assert one(_scout_table()).status == "stated"


def test_handbook_and_pack_claims_are_held_to_their_figures_too():
    table = SourceTable()
    table.add(Source(id=own_id("h09"), kind="handbook", tier="own", access="own", text="A scout is kept for 30 days after it finishes."))
    table.register("pack", tier="B", cls="research", access="reviewed", review="read", text="Buyers wait 12 days for a reply on average.")
    for source_id, claim, quote in (("own:h09", "A scout is kept for 31 days.", "kept for 30 days after it finishes"),
                                    ("s1", "Buyers wait 14 days for a reply.", "wait 12 days for a reply")):
        result = one(table, claim, (source_id,), quote)
        assert (result.status, result.reason) == ("inferred", "figure_missing"), source_id
    assert one(table, "A scout is kept for 30 days.", ("own:h09",), "kept for 30 days after it finishes").status == "stated"


def test_a_scout_source_under_another_id_is_still_judged_by_the_scout_rule():
    """Rule 0 is keyed on the KIND, not only on the id ``own:scout``: a scout source registered as ``s1`` beside a page
    holding the exact quote must not let the page raise the claim (review 2026-10-08, fix round 1)."""
    table = SourceTable()
    table.register("scout", tier="own", access="own", text=SCOUT_TEXT, fields=(ScoutField("Size unknown", "unknown"),))
    read(table)                                                                         # s2: verified, holds QUOTE
    result = one(table, TEXT, ("s1", "s2"), QUOTE)
    assert (result.status, result.reason) == ("inferred", "scout_inferred")
    assert one(table, TEXT, ("s2",), QUOTE).status == "stated"                          # control: the page alone


@pytest.mark.parametrize("fields", [
    {"stale": True}, {"access": "read"}, {"access": "snippet"}, {"review": "inferred"}, {"review": "summary_only"},
], ids=["stale", "access-read", "access-snippet", "review-inferred", "review-summary-only"])
def test_a_pack_claim_not_read_reviewed_and_fresh_lowers_a_live_page_cited_beside_it(fields):
    """Each clause of the pack demotion on its own: the page holds the quote and would be stated alone."""
    table = SourceTable()
    read(table)                                                                         # s1: verified, holds QUOTE
    table.register("pack", **{"tier": "B", "cls": "research", "access": "reviewed", "review": "read",
                              "text": "Anchoring: the first offer sets the range of the talk.", **fields})
    result = one(table, ids=("s1", "s2"))
    assert (result.status, result.reason) == ("inferred", "pack_unread")


def test_a_read_reviewed_fresh_pack_beside_a_live_page_leaves_it_stated():
    """The control of the test above: the same pack, read, reviewed and fresh, does not lower the page."""
    table = SourceTable()
    read(table)
    table.register("pack", tier="B", cls="research", access="reviewed", review="read",
                   text="Anchoring: the first offer sets the range of the talk.")
    assert one(table, ids=("s1", "s2")).status == "stated"


def test_a_stale_handbook_entry_is_inferred_however_exact_its_quote():
    table = SourceTable()
    table.add(Source(id=own_id("h03"), kind="handbook", tier="own", access="own", text=ENTRY, stale=True))
    result = one(table, "A scout returns companies and roles.", ("own:h03",), "returns companies and roles to call")
    assert (result.status, result.reason) == ("inferred", "stale_source")


# ── order, citations, suggestions ───────────────────────────────────────────────────────────────────────────────────

def test_claims_come_back_in_order_and_cited_is_true_for_exactly_the_sources_that_survive():
    table = SourceTable()
    read(table), read(table, text="Unused page text that nobody cites."), read(table, text="Third page.")
    out = grade([ProposedClaim("one", ("s3", "s99")), ProposedClaim("two", ()), ProposedClaim(TEXT, ("s1",), QUOTE)], table)
    assert [c.text for c in out] == ["one", "two", TEXT] and [c.status for c in out] == ["inferred", "unknown", "stated"]
    assert [s.cited for s in table] == [True, False, True] and out[0].source_ids == ("s3",)


def test_the_kept_quote_has_its_unseen_characters_stripped():
    table = table_with_page()
    assert one(table, quote=f"\U0000202e{QUOTE}\U0000200b ").quote == QUOTE


def test_a_claim_is_frozen_and_hashable():
    result = one(table_with_page())
    with pytest.raises(AttributeError):
        result.status = "unknown"
    assert hash(result) == hash(one(table_with_page()))


@pytest.mark.parametrize("text, stays", [
    ("Try the fit filter first", True), ("Open the second lead", True), ("Filter to 3 leads", True),
    ("Most buyers (61%) like it", False), ("A 12 month window works", False), ("Raise it 3.5 points", False),
    ("Raise it 3,5 points", False), ("Try 12\U000000a0500 as a start", False), ("100% of them", False), ("Try a 5% change", False), ("Raise it a hundred times", False), ("Try tusen kronor", False),
    ("", None), ("   ", None)])
def test_a_suggestion_with_a_figure_of_two_digits_or_a_percent_sign_moves_to_the_claims_as_unknown(text, stays):
    kept, moved = vet_suggestions([text])
    if stays is None:
        assert kept == () and moved == []
    elif stays:
        assert kept == (" ".join(text.split()),) and moved == []
    else:
        assert kept == () and moved == [Claim(" ".join(text.split()), "unknown", (), "", "figure_in_suggestion")]


@pytest.mark.parametrize("raw, cleaned", [
    ("Raise it to 1\U0000200b2 leads", "Raise it to 12 leads"),            # zero-width space between the digits
    ("Hundreds of teams", "Hundreds of teams"), ("Tusen kronor r\U000000e4cker", "Tusen kronor r\U000000e4cker"),
    ("Try 5 \U0000ff05 more", "Try 5 \U0000ff05 more"),                    # full-width percent sign
    ("Try \U000000b9\U000000b2 calls", "Try \U000000b9\U000000b2 calls"),  # superscript digits
    ("Make a dozen calls", "Make a dozen calls"), ("Ett dussin samtal", "Ett dussin samtal"),
    ("Raise it a trillion times", "Raise it a trillion times"),
])
def test_a_figure_hidden_by_an_invisible_character_a_width_form_or_capitals_is_still_a_claim(raw, cleaned):
    kept, moved = vet_suggestions([raw])
    assert kept == () and moved == [Claim(cleaned, "unknown", (), "", "figure_in_suggestion")]


def test_a_kept_suggestion_has_its_hidden_characters_stripped_and_a_non_string_is_skipped():
    kept, moved = vet_suggestions(["Open the\U0000200b second\U0000202e lead", None, 7, "Next"])
    assert kept == ("Open the second lead", "Next") and moved == []


def test_suggestions_keep_their_order_and_collapse_whitespace():
    kept, moved = vet_suggestions(["b  step", "a 99 step", "c step"])
    assert kept == ("b step", "c step") and [m.text for m in moved] == ["a 99 step"]


def test_grade_keeps_its_invariants_over_seeded_random_claims():
    """Properties, not examples: whatever the model cites and quotes, the status and the reason are in their closed
    vocabularies, status is never the model's, an unknown claim is one with no held source, a kept quote is verbatim
    in a cited source and at most 25 words, a stated claim never rests on an unreviewed source. Seeded: a failure
    names the proposal."""
    ids = ["s1", "s2", "s3", "s4", "s5", "own:h02", SCOUT_ID, "s99", ""]
    quotes = [QUOTE, "Procurement teams ask for a pilot before a contract", "first offer sets the range", "Fit 82 for the offer",
              "not on any page at all", "", "enterprise", "x " * 30]
    texts = [TEXT, "A claim without a figure.", "A claim of 73% here.", "Fit is 82 for the offer.", "Sixty percent of buyers."]
    rng = random.Random(20261006)

    def build():
        table = SourceTable()
        read(table, text="An unrelated first page about nothing in particular, long enough.")
        read(table)
        read(table, host="x.example", tier="unreviewed")
        read(table, host="en.wikipedia.org", tier="C", capped=True)
        read(table, stale=True)
        table.add(Source(id=own_id("h02"), kind="handbook", tier="own", access="own", text="the first offer sets the range of the talk"))
        table.add(Source(id=SCOUT_ID, kind="scout", tier="own", access="own", text="Fit 82 for the offer.",
                         fields=(ScoutField("Fit 82 for the offer", "stated"),)))
        return table

    for _ in range(1_500):
        claims = [ProposedClaim(rng.choice(texts), tuple(rng.choice(ids) for _ in range(rng.randint(1, 3))), rng.choice(quotes),
                                rng.choice(["", "stated", "inferred", "unknown"])) for _ in range(rng.randint(1, 3))]
        table = build()
        out = grade(claims, table)
        assert out == grade([ProposedClaim(c.text, c.source_ids, c.quote, "") for c in claims], build()), claims
        for proposed, claim in zip(claims, out):
            assert claim.status in STATUSES and claim.reason in REASONS, (proposed, claim)
            assert (claim.status == "unknown") == (not claim.source_ids), (proposed, claim)
            if claim.status == "stated":
                assert all(table[i].tier != "unreviewed" for i in claim.source_ids), (proposed, claim)
            if claim.quote:
                assert len(claim.quote.split()) <= 25
                assert any(grounds_in(claim.quote, table[i].norm_text) for i in claim.source_ids), (proposed, claim)
