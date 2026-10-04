"""The provenance record as a page (plan workstream D; architecture plan WP3/WP9): what the owner's route
(``api/runs.py``, ``/api/runs/{id}/sources``) and the visitor's (``api/public.py``, ``/api/public/runs/{token}/sources``)
answer — one shape, built once here. The visitor's passes every row through ``publicview.public_source``; the owner's
serves them as they are stored."""

from __future__ import annotations

from typing import Any, Callable

from .. import __version__
from ..config import Settings
from ..hosting import TERMS_VERSION, Hosting
from ..store import OUTCOME_MARKS, SOURCE_LANES, SOURCES_PAGE_MAX
from .errors import Problem

PAGE_DEFAULT = 200


def page_limit(limit: int) -> int:
    """``limit`` held to 1..``store.SOURCES_PAGE_MAX`` — here, not only in the store, so a plane that is not the local
    one serves the same page size."""
    return max(1, min(SOURCES_PAGE_MAX, limit))


def lane_or_400(lane: str) -> str:
    """A lane of the record, or "" for all of them. Anything else is a 400: a typo must not read as an empty lane,
    which the explorer says means "not used in this scout"."""
    if lane and lane not in SOURCE_LANES:
        raise Problem(400, f"There is no lane called that. The lanes are: {', '.join(sorted(SOURCE_LANES))}.",
                      code="unknown_lane")
    return lane


def sources_page(items: list[dict[str, Any]], after: int, counts: dict[str, dict[str, int]], *,
                 project: Callable[[dict[str, Any]], dict[str, Any]] = lambda item: item) -> dict[str, Any]:
    """``{items, next_after, counts}``: the rows after ``after`` as ``project`` shows them, the seq to ask after next
    (the last row's, or ``after`` again when there was none), and the run's totals per lane and kind."""
    return {"items": [project(item) for item in items], "next_after": items[-1]["seq"] if items else after,
            "counts": {str(name): {str(kind): int(n) for kind, n in kinds.items()} for name, kinds in counts.items()}}


# ── the session as the legacy routes answer it (moved verbatim from ``server.py``, WP23; ``session.py`` has the rest) ─────



def session_limits(settings: Settings, hosting: Hosting) -> dict[str, Any]:
    """Upload and document ceilings always; the spend envelope only in local mode, where it is the
    one operator's own ``backend/.env`` echoed back to them. A hosted client no longer funds a run
    (spec §4.2), so what the service is willing to spend on their behalf is the operator's business,
    not the session's to report — the run itself is still clamped to it either way (``clamp_options``)."""
    limits: dict[str, Any] = {"upload_max_bytes": hosting.upload_max_bytes, "max_documents": hosting.max_documents}
    if not hosting.internet_facing:
        # local mode cannot configure the ceilings, so its own envelope is never reported below itself
        limits["max_budget_eur"] = max(hosting.max_budget_eur, settings.budget_eur)
        limits["max_minutes"] = max(hosting.max_minutes, settings.max_minutes)
        limits["max_n_leads"] = min(settings.max_n_leads, 50)
    return limits


def public_session(settings: Settings, hosting: Hosting) -> dict[str, Any]:
    """What anyone may know before signing in: the mode, the limits, the defaults — no workspace,
    and (spec §4.2) nothing about keys or money on an internet-facing server, whose callers spend
    neither — a hosted client or an anonymous visitor."""
    limits = session_limits(settings, hosting)
    defaults: dict[str, Any] = {"n_leads": settings.default_n_leads}
    if not hosting.internet_facing:
        defaults["budget_eur"] = min(settings.budget_eur, limits["max_budget_eur"])
        defaults["max_minutes"] = min(settings.max_minutes, limits["max_minutes"])
    return {
        "mode": hosting.mode, "offline": settings.offline,
        "signup": hosting.signup if hosting.hosted else "off",
        "key_source": "env",          # always: the operator's own, in both modes (docs/adr/0013)
        "limits": limits,
        "defaults": defaults,
        "outcome_marks": sorted(OUTCOME_MARKS), "demo_website": "nordlys.example" if settings.offline else "",
        "version": __version__, "terms_version": TERMS_VERSION,
        # where the terms a client accepts at sign-up can be read — https only (hosting.py), "" = none
        "processor_terms_url": hosting.terms_url, "privacy_notice_url": hosting.privacy_url,
        "ready": True if hosting.internet_facing else settings.has_key,     # it could not have booted without a key
    }
