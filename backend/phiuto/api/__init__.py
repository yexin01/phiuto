"""The HTTP layer's shared parts, and the public scout's routes (architecture plan ``docs/architecture/
REFACTOR-PLAN-2026-09-29.md`` §4-§5; ledger Ruling 58).

``registry`` (the route table), ``errors`` (the one ``{detail, code}`` shape and the one refusal mapping),
``responses`` (how JSON and exports are written), ``bodies`` (request bodies and the website check), ``deps`` (the
public routes' dependencies: the plane, the rate-limit receipts, the token), ``streams`` (the event stream every
ledger route serves), ``exports`` (json/csv/html) and ``views`` (a page of the provenance record) are leaves: **no
module in this package imports** ``phiuto.server``, which re-imports them under their old names. ``public`` holds
every ``/api/public/*`` route, ``booking`` the booking routes, ``places`` the Google Maps check on a lead, and
``session``, ``accounts``, ``workspace``, ``documents`` and ``runs`` the legacy account and local routes (WP23, moved
verbatim from ``server.py``); ``middleware`` is the guards."""

from __future__ import annotations

from fastapi import FastAPI


def install(app: FastAPI) -> None:
    """Every route of every area, in this order (the routes of one area keep the order they were declared in). Imported
    here, not at the top, so importing the package for one of its leaves loads no route module."""
    from . import accounts, booking, documents, memory, places, public, rules, runs, session, watches, workspace

    for area in (session, accounts, workspace, documents, runs, memory, watches, public, booking, places, rules):
        area.install(app)
