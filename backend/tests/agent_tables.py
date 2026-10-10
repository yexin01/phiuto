"""Builders for the knowledge part's per-turn ``SourceTable`` in the chat tests: the ONE place that spells out how a ``Source`` is
constructed and added, so a change in the knowledge core's constructor is a one-file fix (``knowledge/sources.py``, K0a)."""

from __future__ import annotations

from typing import Any

from phiuto.knowledge.sources import Source, SourceTable

PAGE = ("The statistics office counted 4,300 open sales manager roles in Sweden in 2025. "
        "Most of them were posted by manufacturing firms with fewer than 250 employees.")
QUOTE = "counted 4,300 open sales manager roles in Sweden in 2025"


def source(source_id: str = "s1", **fields: Any) -> Source:
    """A verified page read this turn (tier B, access read) unless ``fields`` say otherwise."""
    base: dict[str, Any] = {
        "kind": "page", "host": "stats.example.invalid", "url": f"https://stats.example.invalid/{source_id}", "title": "Sales roles",
        "publisher": "Statistics Office", "tier": "B", "cls": "official", "access": "read", "fetched_at": "2026-10-06",
        "published": "2026-01-15", "stale": False, "withheld": 0, "text": PAGE}
    base.update(fields)
    return Source(id=source_id, **base)


def table(*sources: Source) -> SourceTable:
    built = SourceTable()
    for item in sources:
        built.add(item)
    return built
