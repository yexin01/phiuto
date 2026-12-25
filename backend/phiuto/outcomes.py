"""What a seller can say happened to a lead, and what each answer is evidence of (``docs/PIPELINE-STEP-5-6-7`` V1, V2).

A mark is one word from a closed set — validated at the API and in the store, so "Meeting", "booked" and "mtg" are not
three outcomes. Some marks say nothing about the lead (``contact`` and ``skip`` are what the seller DID); some say how it
went (``replied``, ``meeting``, ``opportunity``, ``won``, ``lost``); four say what the seller thinks of what Phiuto found:
right (``good_fit``) or wrong (``bad_fit``, ``wrong_person``, ``no_route``). Only the last two groups are evidence about a
score, and only about the dial they touch: a lost DEAL does not show that the company was the wrong kind, so ``lost``
labels nothing.

One mark per lead is current (a later one replaces the earlier), so a lead cannot be both ``wrong_person`` and
``meeting``; the marks before it are kept as history (``marks``). Some marks may carry a reason — also one word from a
closed set, never free text, which is where a person's name would end up. Pure: no I/O. ``store``, ``marks`` and the API
import the sets from here.
"""

from __future__ import annotations

from collections.abc import Mapping

ACTIONS = frozenset({"contact", "skip"})
PROGRESS = frozenset({"replied", "meeting", "opportunity", "won", "lost"})
FEEDBACK = frozenset({"good_fit", "bad_fit", "wrong_person", "no_route"})
MARKS = ACTIONS | PROGRESS | FEEDBACK

# the reasons a mark may carry; a mark not listed here takes none
REASONS: Mapping[str, tuple[str, ...]] = {
    "bad_fit": ("wrong_sector", "too_small", "too_big", "wrong_geo", "competitor", "already_customer", "other"),
}

# per dial of a lead's confidence: the marks that count as the score having been right, and as wrong. Anything else
# labels nothing for that dial.
DIALS = ("company_fit", "person_identification", "route")
POSITIVE: Mapping[str, frozenset[str]] = {
    "company_fit": frozenset({"good_fit", "meeting", "opportunity", "won"}),
    "person_identification": frozenset({"replied", "meeting", "opportunity", "won"}),
    "route": frozenset({"replied", "meeting", "opportunity", "won"}),
}
NEGATIVE: Mapping[str, frozenset[str]] = {
    "company_fit": frozenset({"bad_fit"}),
    "person_identification": frozenset({"wrong_person"}),
    "route": frozenset({"no_route"}),
}


def reason_allowed(mark: str, reason: str) -> bool:
    """Whether ``mark`` may carry ``reason``; "" (none given) is always allowed."""
    return not reason or reason in REASONS.get(mark, ())


def label(dial: str, mark: str) -> bool | None:
    """Was the score of ``dial`` right (True), wrong (False) or not tested (None) by ``mark``?"""
    if mark in POSITIVE.get(dial, ()):
        return True
    if mark in NEGATIVE.get(dial, ()):
        return False
    return None
