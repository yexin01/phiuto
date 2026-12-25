"""The target, learned from the seller's own customers.

A model guesses which industry classes a seller sells to; a seller's customers ARE in some, and the open registers say
which. Each named customer is looked up by name in the registers that can be asked, and the classes, head-counts and
postal towns of the ones found drive the register enumeration and the query wording.

Deterministic (no model), bounded (:data:`MAX_NAMES` lookups, each remembered for the run by its register) and careful:
a name that reads as a person's is never looked up, and a name that could be more than one company is skipped rather
than guessed at. Only company names are sent, only those the seller's own site prints
(``understand.printed_by_the_site``), and only to the registers of the goal's countries. France's is not asked: that
adapter is built so that it cannot look anybody up (``registers_fr``).
"""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from . import namesafe
from .apiclient import ApiUnavailable
from .registers import CompanyRecord

MAX_NAMES = 6             # customers looked up in one run
_MAX_CLASSES = 6
_MAX_TOWNS = 3
_REPLACES_FROM = 2        # this many customers with a class replace the guessed classes; fewer only add to them
_NAME_CHARS = 80
# classes that say how a company is owned, not what it does: holding companies and head offices, and "not stated"
_NOT_A_TRADE = frozenset({"6420", "6421", "6422", "7010", "0000", "9999"})
# one legal form, spelled out or short, and a company's form listed or not: neither contradicts the other
_SAME_FORM = {"aktiebolag": "ab", "aktiebolaget": "ab", "handelsbolag": "hb", "kommanditbolag": "kb", "limited": "ltd",
              "incorporated": "inc", "corporation": "corp", "asa": "as", "oyj": "oy"}


@dataclass(frozen=True)
class CustomerTarget:
    """What the matched customers say about the target. Empty when none was matched: nothing changes then."""

    asked: int = 0
    matched: tuple[CompanyRecord, ...] = ()

    @property
    def classed(self) -> int:
        """Matched customers whose class says what they do."""
        return sum(1 for r in self.matched if r.code and r.code not in _NOT_A_TRADE)

    @property
    def replaces(self) -> bool:
        return self.classed >= _REPLACES_FROM

    @property
    def codes(self) -> list[str]:
        """Their industry classes, the commonest first."""
        seen = Counter(r.code for r in self.matched if r.code and r.code not in _NOT_A_TRADE)
        return [code for code, _n in seen.most_common(_MAX_CLASSES)]

    @property
    def numbers(self) -> frozenset[tuple[str, str]]:
        """``(country, organisation number digits)`` of each: they are customers, never leads."""
        return frozenset((r.country, re.sub(r"\D", "", r.orgnr)) for r in self.matched if re.sub(r"\D", "", r.orgnr))

    def size_band(self) -> tuple[int | None, int | None]:
        """Half the smallest customer to twice the largest, from those with a head-count on file; ``(None, None)`` when
        fewer than two have one, which says nothing about a band."""
        heads = [r.employees for r in self.matched if r.employees]
        if len(heads) < _REPLACES_FROM:
            return None, None
        return max(1, min(heads) // 2), max(heads) * 2

    def towns(self, country: str) -> list[str]:
        return list(dict.fromkeys(r.city for r in self.matched if r.country == country and r.city))[:_MAX_TOWNS]

    def labels(self, language: str) -> list[str]:
        """What a register calls their trades, in ``language``."""
        return list(dict.fromkeys(r.label for r in self.matched
                                  if r.label and r.label_language == language and r.code not in _NOT_A_TRADE))


def lookup_names(customers: Sequence[str]) -> list[str]:
    """The customers that can be looked up: company names only, each once, the first :data:`MAX_NAMES`. A web address
    is no registered name; a name that reads as a person's is left alone; and one short word without a legal form
    ("SKF", "Nova") is shared by too many firms to settle."""
    out: dict[str, str] = {}
    for entry in customers:
        name = " ".join(namesafe.clean(str(entry)).split())
        if not name or len(name) > _NAME_CHARS or ("." in name and " " not in name) or namesafe.looks_personal(name):
            continue
        key = namesafe.company_key(name)
        if not key or (" " not in key and len(key) < 5 and not namesafe.has_legal_form(name)):
            continue
        out.setdefault(key, name)
        if len(out) == MAX_NAMES:
            break
    return list(out.values())


def _written(name: str) -> str:
    """A name with its legal form kept: what tells "Nordic Steel AB" from "Nordic Steel AS"."""
    return " ".join(namesafe.fold(word) for word in re.findall(r"[^\W_]+", name))


def _forms(name: str) -> set[str]:
    words = (namesafe.fold(word) for word in re.findall(r"[^\W_]+(?:/[^\W_]+)*", name))
    return {_SAME_FORM.get(word, word) for word in words if word in namesafe.LEGAL_FORMS}


def _another_form(written: str, registered: str) -> bool:
    """"Nordwerk GmbH" is not "Nordwerk AS": both names carry a legal form and they share none."""
    mine, theirs = _forms(written), _forms(registered)
    return bool(mine and theirs and not mine & theirs)


def _the_one(name: str, answers: list[tuple[list[CompanyRecord], bool]]) -> CompanyRecord | None:
    """The one company ``name`` can only be, from every register that answered, else None."""
    if not answers or not all(complete for _found, complete in answers):
        return None                       # a register had more answers than it showed: a namesake may be among them
    found = list({(r.country, r.orgnr): r for records, _c in answers for r in records}.values())
    if namesafe.has_legal_form(name):
        if len(found) > 1:
            found = [r for r in found if _written(r.name) == _written(name)]
        found = [r for r in found if not _another_form(name, r.name)]     # a single hit too: a namesake elsewhere
    return found[0] if len(found) == 1 else None


async def match_customers(customers: Sequence[str], registers: Sequence[Any]) -> CustomerTarget:
    """``customers`` looked up in every national register that can be asked. A register that cannot be reached is asked
    no further; the others still answer."""
    askable = [r for r in dict.fromkeys(registers) if r.countries and callable(getattr(r, "lookup", None))]
    names = lookup_names(customers)
    if not askable or not names:
        return CustomerTarget()

    async def ask(register: Any) -> list[tuple[list[CompanyRecord], bool]]:
        answers: list[tuple[list[CompanyRecord], bool]] = []
        for name in names:                # one at a time: an open API allows one address only so many at once
            try:
                answers.append(await register.lookup(name))
            except ApiUnavailable:
                break
        return answers

    per_register = await asyncio.gather(*(ask(register) for register in askable))
    matched: dict[tuple[str, str], CompanyRecord] = {}
    for i, name in enumerate(names):
        record = _the_one(name, [answers[i] for answers in per_register if i < len(answers)])
        if record is not None:
            matched.setdefault((record.country, record.orgnr), record)
    return CustomerTarget(asked=len(names), matched=tuple(matched.values()))
