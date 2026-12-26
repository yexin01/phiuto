"""``size.class`` for Sweden — the employee-size class of a limited company, from SCB's business-register API
(Statistiska centralbyrån, ``apiafr.scb.se``; reviewed 2026-10-11 against the published OpenAPI document).

Why it exists: the Swedish register file that backs the free register tier holds no head-count, so the size criterion
("10 to 50 employees") of nearly every Swedish run was left to a sentence on the company's own site that most sites never
write (``filings_se`` closes the gap for the roughly half of companies that file their annual report digitally). SCB's
register gives every employer an *employee class* ("20-49 anställda"), which decides the criterion whenever the whole class
lies inside the buyer's size range, or wholly outside it.

What it is, as deliberately: **off unless the operator holds a key** (``SCB_API_KEY``; one is issued after a BankID
registration at registreraafr.scb.se, whose terms this code has not seen, so the key is the operator's acceptance of
them) and local-demo only, like the other vendors whose terms the founder has not signed (``hosting`` refuses it in the
hosted and public modes). One request per company, at most ``cap`` a run, and one more per run for SCB's own table of
class labels. Nothing is sent but the organisation number of a company that passed ``valid_orgnr`` (which refuses a
personal identity number, so a sole trader never reaches SCB) and the key; of what comes back, **only the class code is
read**: not the name, the address, the contact flags or anything else the record holds.

The class table is read from SCB at run time, not written out here, because this code could not see it without a key: its
labels are parsed ("20-49 anställda" → 20 to 49), and a label this module does not understand is a class that decides
nothing. A failure of any kind — a refused key, a spent quota, the nightly window (04:00, 30 minutes), a changed shape —
costs the figure and never the run.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass

from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .htmltext import valid_orgnr

log = logging.getLogger("phiuto.scb_api")

SCB_HOST = "apiafr.scb.se"
_BASE = f"https://{SCB_HOST}/v1"
_CLASSES_URL = f"{_BASE}/kodtabeller/anstklkoder"
_ENTITY_URL = f"{_BASE}/juridiskaenheter"          # + "/16" + the ten digits: SCB's number for a legal person
_THOUSANDS = r"\d{1,3}(?:[  ]\d{3})+"
_NUMBER = re.compile(rf"{_THOUSANDS}|\d+")
_OPEN_ENDED = re.compile(r"\+|eller fler|och fler|fler än|mer än|över|minst|≥|>", re.I)


@dataclass(frozen=True)
class SizeClass:
    code: str
    label: str            # SCB's own words for the class, e.g. "20-49 anställda"
    low: int              # the fewest employees the class holds
    high: int | None      # the most; None when the class has no upper end


def class_bounds(label: str) -> tuple[int, int | None] | None:
    """The employees a class label stands for, or None for a label that does not say ("Okänt"). Understood: ``0``, ``a-b``
    (also with an en dash, "till", or spaces inside a number: "1 000-1 999") and an open end (``500+``, "fler än 500").
    Anything else is not guessed at."""
    numbers = [int(re.sub(r"\D", "", n)) for n in _NUMBER.findall(label or "")]
    if len(numbers) == 2 and numbers[0] <= numbers[1] and re.search(r"[-–—]|till", label, re.I):
        return numbers[0], numbers[1]
    if len(numbers) == 1:
        if _OPEN_ENDED.search(label):
            return numbers[0], None            # "more than 500" is read as 500 and up: a bound never decides wrongly this way
        if numbers[0] == 0:
            return 0, 0
    return None


class ScbRegister:
    """What one run may ask of SCB (``Sources.scb``). Never raises: a company SCB does not know, a class the label table does
    not explain and an unavailable service all answer ``None``, which leaves the criterion to the sources after this one."""

    name = "SCB business register (Företagsregistret)"

    def __init__(self, api: ApiClient, key: str, *, cap: int = 60) -> None:
        self.api, self._key, self.cap = api, key, cap
        self.asked = 0
        self._failed_in_a_row = 0
        self._dead = False                                  # the key was refused: no other request is worth making
        self._classes: dict[str, str] | None = None
        self._classes_tried = False
        self._classes_lock = asyncio.Lock()                 # companies are assessed together: they wait for ONE table load
        self._memory: dict[str, SizeClass | None] = {}

    @property
    def available(self) -> bool:
        return bool(self._key) and not self._dead and self._failed_in_a_row < 3

    async def aclose(self) -> None:
        await self.api.aclose()

    def _headers(self) -> dict[str, str]:
        return {"X-API-Key": self._key, "Accept": "application/json"}

    def _stand_down(self, exc: ApiUnavailable) -> None:
        if exc.status in (401, 403):
            self._dead = True
            log.warning("SCB_API_KEY was refused by SCB (HTTP %s): no more lookups this run", exc.status)
        else:
            self._failed_in_a_row += 1
            log.info("SCB business register not read: HTTP %s", exc.status or "-")

    async def _labels(self) -> dict[str, str]:
        async with self._classes_lock:
            if not self._classes_tried:
                self._classes_tried = True
                try:
                    with expected_shape("SCB code table"):
                        data = await self.api.get_json(_CLASSES_URL, headers=self._headers())
                        self._classes = {str(int(row["kod"])): str(row["klartext"]) for row in data}
                except ApiUnavailable as exc:
                    self._stand_down(exc)
        return self._classes or {}

    async def size_class(self, orgnr: str) -> SizeClass | None:
        digits = re.sub(r"\D", "", orgnr or "")
        if digits in self._memory:
            return self._memory[digits]
        if not valid_orgnr(digits) or not self.available or self.asked >= self.cap:
            return None
        labels = await self._labels()
        if not labels:
            return None
        self.asked += 1
        try:
            with expected_shape("SCB business register"):
                data = await self.api.get_json(f"{_ENTITY_URL}/16{digits}", headers=self._headers())
                stated = "" if data["anstKl"] is None else str(data["anstKl"]).strip()
                code = str(int(stated)) if stated else ""      # a record with no class is an answer, not a broken service
                own = re.sub(r"\D", "", str(data.get("peOrgNr") or data.get("orgNr") or ""))
        except ApiUnavailable as exc:
            if exc.status == 404:                           # SCB does not know the number: an answer, not a failure
                self._failed_in_a_row = 0
                self._memory[digits] = None
            else:
                self._stand_down(exc)
            return None
        self._failed_in_a_row = 0
        found: SizeClass | None = None
        label = labels.get(code, "")
        bounds = class_bounds(label)
        if bounds is not None and own.endswith(digits):     # the record must be the company's own (the path is only a request)
            found = SizeClass(code=code, label=label, low=bounds[0], high=bounds[1])
        self._memory[digits] = found
        return found


def entity_url(orgnr: str) -> str:
    """The address of the record, for the provenance row (it needs the operator's key to open)."""
    digits = re.sub(r"\D", "", orgnr or "")
    return f"{_ENTITY_URL}/16{digits}"
