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
    """Seen red 2026-10-09 (scratch copy; mutant: ``fence`` marks ``text`` instead of ``text[:FENCE_MAX_CHARS]``: more body than the clip)."""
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
    """Seen red 2026-10-09 (scratch copy; mutant: ``marked = _whole_lines(...)`` read without ``_whole_lines``)."""
    src = SourceTable().register("page", host="a.example.invalid", tier="B", access="read")
    lines = fence(src, line_break * FENCE_MAX_CHARS).split("\n")
    assert len("\n".join(lines[1:-1])) <= FENCE_OUTPUT_MAX and all(line == "| " for line in lines[1:-1])


def test_the_fence_is_linear_and_many_short_lines_cost_about_what_one_long_line_costs() -> None:
    def fenced(body: str) -> str:
        return fence(SourceTable().register("page", host="a.example.invalid", tier="B", access="read"), body)

    assert cpu_ratio(fenced, lambda n: "Buyers ask about price. " * (n // 24), 6_000) < LINEAR_RATIO_MAX
    assert cpu_pair(fenced, "a" * FENCE_INPUT_MAX, "a\n" * (FENCE_INPUT_MAX // 2)) < SHORT_LINES_RATIO_MAX


def test_grounds_in_agrees_with_grounds_claim_on_hostile_pages_and_quotes() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``holds`` reads ``len(key) > htmltext.MIN_QUOTE``)."""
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
    """Seen red 2026-10-09 (scratch copy; the brief's mutant ``if passed and not demoted:`` -> ``if passed:`` alone stays GREEN
    because live code has two more layers; RED only with all three removed: that line, the ``passed = []`` guard after
    ``_demotes`` and the ``unreviewed_source`` return in ``_judge_text``: ``stated over unreviewed``)."""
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
