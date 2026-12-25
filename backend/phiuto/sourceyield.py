"""What each source of a run produced: candidates, companies that fit, and leads — counts only.

A source is an adapter (a register, a map, a search), the host of a list page that was mined, the metered search or the
seller's own list: whatever ``Company.source_name`` says. A leaf: it reads models and nothing else.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from .models import Company, FunnelStep, Lead

PAID_SOURCE = "web search (OpenAI)"
LIST_SOURCE = "your target list"
# the two sources a run has without any of the free or keyed ones: a run with nothing else reports its yield by origin,
# as it always has
_ALWAYS_THERE = frozenset({PAID_SOURCE, LIST_SOURCE})
_FITS = frozenset({"qualifying", "unreachable", "company_only"})     # an undecidable lead did not fit
_COUNTED = re.compile(r"(\d+) candidates ")          # how a per-source row's note starts


def source_label(company: Company) -> str:
    return company.source_name or (LIST_SOURCE if company.origin == "seller_list" else PAID_SOURCE)


def count_candidates(into: dict[str, int], queue: Iterable[Company]) -> None:
    """``queue``'s companies, added to the run's candidates per source."""
    for company in queue:
        label = source_label(company)
        into[label] = into.get(label, 0) + 1


def candidates_in(rows: Iterable[FunnelStep]) -> dict[str, int] | None:
    """The candidates per source, read back from the rows :func:`yield_by_source` wrote — a stored report is counted
    again after an erasure and keeps no other record of them. None for a report by origin, which stays one."""
    return {row.label: int(found[1]) for row in rows if (found := _COUNTED.match(row.note))} or None


def yield_by_source(leads: list[Lead], candidates: Mapping[str, int], *, people: bool) -> list[FunnelStep]:
    """One row a source — ``count`` is its leads, the note its candidates, fits and (with people) named leads — or
    ``[]`` when no source beyond the paid search and the seller's list took part."""
    got: dict[str, list[Lead]] = {label: [] for label in candidates}
    for lead in leads:
        got.setdefault(source_label(lead.company), []).append(lead)
    if set(got) <= _ALWAYS_THERE:
        return []
    rows = []
    for label, theirs in got.items():
        fit = sum(1 for lead in theirs if lead.status in _FITS)
        note = f"{candidates.get(label, 0)} candidates · {fit} fit"
        if people:
            note += f" · {sum(1 for lead in theirs if lead.person)} with a named person"
        rows.append(FunnelStep(label=label, count=len(theirs), note=note))
    return rows
