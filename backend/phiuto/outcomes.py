"""What a seller can say happened to a lead, and what each answer is evidence of (``docs/PIPELINE-STEP-5-6-7`` V1, V2).

A mark is one word from a closed set — validated at the API and in the store, so "Meeting", "booked" and "mtg" are not
three outcomes. Some marks say nothing about the lead (``contact`` and ``skip`` are what the seller DID); some say how it
went (``replied``, ``meeting``, ``opportunity``, ``won``, ``lost``); three say what Phiuto got wrong (``bad_fit``,
``wrong_person``, ``no_route``). Only the last two groups are evidence about a score, and only about the dial they touch:
a lost DEAL does not show that the company was the wrong kind, so ``lost`` labels nothing.

One mark per lead is kept (a later one replaces the earlier), so a lead cannot be both ``wrong_person`` and ``meeting``.
Pure: no I/O. ``store`` and the API import the set from here.
"""

from __future__ import annotations

from collections.abc import Mapping

ACTIONS = frozenset({"contact", "skip"})
PROGRESS = frozenset({"replied", "meeting", "opportunity", "won", "lost"})
FEEDBACK = frozenset({"bad_fit", "wrong_person", "no_route"})
MARKS = ACTIONS | PROGRESS | FEEDBACK

# per dial of a lead's confidence: the marks that count as the score having been right, and as wrong. Anything else
# labels nothing for that dial.
DIALS = ("company_fit", "person_identification", "route")
POSITIVE: Mapping[str, frozenset[str]] = {
    "company_fit": frozenset({"meeting", "opportunity", "won"}),
    "person_identification": frozenset({"replied", "meeting", "opportunity", "won"}),
    "route": frozenset({"replied", "meeting", "opportunity", "won"}),
}
NEGATIVE: Mapping[str, frozenset[str]] = {
    "company_fit": frozenset({"bad_fit"}),
    "person_identification": frozenset({"wrong_person"}),
    "route": frozenset({"no_route"}),
}


def label(dial: str, mark: str) -> bool | None:
    """Was the score of ``dial`` right (True), wrong (False) or not tested (None) by ``mark``?"""
    if mark in POSITIVE.get(dial, ()):
        return True
    if mark in NEGATIVE.get(dial, ()):
        return False
    return None
