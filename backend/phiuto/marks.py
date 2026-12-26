"""What the seller said about a lead, kept as history with the facts it was about (docs/adr/0024).

``mark_events`` is only ever appended to by a mark: a later mark, or taking one back, is another row, and the current mark
of a lead is its newest row. A visitor's scout is the exception and keeps that newest row alone: nothing there reads
further back, and a public route must not grow its database with every press. Each row carries the company-level facts of that moment (numbers, closed words and codes),
never a person's name, title or address and never a sentence a page or a model wrote, so a mark still means something once
the run's result has been swept. The ``outcomes`` table keeps the current mark beside it, written in the same
transaction: the run view, the export and calibration read it, and marks made before this history existed are only there.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, TypeVar

from . import memory, namesafe
from .config import Settings
from .deliver import CONFIDENCE_VERSION, PLAYBOOK_MATCH
from .geo import REGIONS, country_code
from .models import now_iso
from .outcomes import DIALS, MARKS, label, reason_allowed
from .redact import without_personnummer
from .store import Store
from .tables import Scrub
from .urls import registrable_domain

log = logging.getLogger("phiuto.marks")

WITHDRAWN = "withdrawn"         # the ``mark`` of an event that takes the mark before it back
# in ``meta``: the first mark event company memory was not told of, because it was switched off
_UNREAD = "company_memory_unread"
# What a register's file said about a row, which results and marks written before it had a field of its own
# (``registers.RegisterHit.note``) hold as the company's sector. It names a file, not an industry: every company of that
# register has it, so a rule made of it would take them all.
_FILE_NOTE = re.compile(r"\bSNI \d{4} class match \(file of ")

_DIALS = ("company_fit", "person_identification", "timing")
_ORIGINS = frozenset({"search", "lookalike", "signal_first", "seller_list", "register", "directory"})
_CRITERION_ID = re.compile(r"C(-[a-z]+)?\d{0,4}\Z")
_LABEL_CHARS, _LABEL_WORDS = 60, 8
# a written head count: "1 200", "1.200", "1,200", "1'200", and with the narrow and thin spaces typography puts there
_HEADCOUNT = re.compile(r"\d+(?:[ \u00a0\u2009\u202f.,'\u2019]\d{3})*")
# "2k+", "1.5 million": a figure in thousands, which read by its digits alone is a very small company
_IN_THOUSANDS = re.compile(r"\d\s*(?:k|thousand|tusen|tusind|tausend|tsd|million|miljon|mio)\b", re.IGNORECASE)


class UnknownLead(LookupError):
    """The run holds no lead of this id, and nothing was said about one before."""


@dataclass(frozen=True)
class MarkEvent:
    id: int
    ts: str
    run_id: str
    lead_id: str
    company_key: str            # ``memory.company_key``; "" when the lead had none or an erasure took it
    mark: str                   # one of ``outcomes.MARKS``, or ``WITHDRAWN``
    reason: str                 # one of ``outcomes.REASONS[mark]``, or ""
    actor: str                  # the signed-in user's id ("local" on this machine)
    facts: dict[str, Any]       # ``facts_of``
    manifest: str               # hash of the engine's version when the mark was taken


def size_band(employees: str) -> str:
    """The head-count class of what a register or a page gave ("120", "20-49", "1 200"): "1-9", "10-49", "50-249",
    "250+", or "" when no number is readable. A range counts by its lower end. A figure written in thousands is not
    read: it gets no class, so no rule acts on it."""
    text = str(employees or "")
    found = None if _IN_THOUSANDS.search(text) else _HEADCOUNT.search(text)
    count = int(re.sub(r"\D", "", found.group())) if found else 0
    if count < 1:
        return ""
    return "1-9" if count < 10 else "10-49" if count < 50 else "50-249" if count < 250 else "250+"


def is_file_note(value: object) -> bool:
    """Whether a stored "sector" is a register file's note (``_FILE_NOTE``) and so says nothing about the company."""
    return bool(_FILE_NOTE.search(str(value or "")))


def _label(value: object) -> str:
    """A sector as a short label, or "". It can come from a model's reading of a page, so nothing that reads as a
    sentence, names somebody or holds a contact detail is kept."""
    text = " ".join(str(value or "").split())
    if (is_file_note(text) or len(text) > _LABEL_CHARS or len(text.split()) > _LABEL_WORDS or ". " in text
            or any(c in text for c in "!?@")):
        return ""
    return without_personnummer(namesafe.safe_text(text))


def _country(company: dict[str, Any]) -> str:
    for value in (str(company.get(key) or "").strip() for key in ("register_country", "country")):
        if " ".join(value.split()).casefold() in REGIONS:       # "Nordics", "EU": several countries, so none of them
            continue
        # the geo table first: "UK" is the "GB" that "United Kingdom" is
        code = country_code([value]) or (value.upper() if re.fullmatch(r"[A-Za-z]{2}", value) else "")
        if code:
            return code
    return ""


def _segment_id(strategy: dict[str, Any] | None, lead: dict[str, Any]) -> str:
    """The playbook segment the delivery said this lead belongs to, by the id the run's playbook gives it."""
    named = {line.removeprefix(PLAYBOOK_MATCH) for line in lead.get("why") or []
             if isinstance(line, str) and line.startswith(PLAYBOOK_MATCH)}
    return next((str(segment.get("id") or "")[:64] for segment in (strategy or {}).get("segments") or []
                 if segment.get("name") in named), "")


def facts_of(run: dict[str, Any], lead: dict[str, Any]) -> dict[str, Any]:
    """The company-level facts of a stored lead, as ``mark_events.facts_json`` keeps them."""
    company, confidence = lead.get("company") or {}, lead.get("confidence") or {}
    origin = str(company.get("origin") or "")
    return {
        "confidence_version": CONFIDENCE_VERSION,
        **{dial: float(confidence.get(dial) or 0.0) for dial in _DIALS},
        "origin": origin if origin in _ORIGINS else "",
        "segment": _segment_id(run.get("strategy"), lead),
        "sector": _label(company.get("sector")),
        "size_band": size_band(company.get("employees")),
        "country": _country(company),
        "failed_criteria": [c["criterion_id"] for c in lead.get("criteria") or []
                            if c.get("verdict") == "fail" and _CRITERION_ID.match(str(c.get("criterion_id") or ""))],
    }


def version_stamp(settings: Settings) -> tuple[str, str]:
    """``(hash, manifest as JSON)`` of the code, formula, prompts and models in use — what a mark and a run's record say
    made them; ``("", "")`` when it cannot be read."""
    try:
        from .evalkit import versions       # here: evaluation code, not otherwise loaded by a server
        stamp = json.dumps(versions.manifest(settings), sort_keys=True)
    except (ImportError, OSError, ValueError) as exc:
        log.warning("the version of the engine could not be read: %s", type(exc).__name__)
        return "", ""
    return hashlib.sha256(stamp.encode()).hexdigest()[:16], stamp


def _stored_lead(store: Store, run_id: str, lead_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    run = store.get_run(run_id) or {}
    for lead in (run.get("result") or {}).get("leads") or []:
        if lead.get("id") == lead_id:
            return run, lead
    return None


def _key_of(lead: dict[str, Any]) -> str:
    return memory.stored_key(lead.get("company") or {})


def _about(store: Store, run: dict[str, Any], lead: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """(company key, company name, facts) of a stored lead, as a mark may keep them. Nothing of a company that is an
    erased person: an erasure leaves the domain in a stored result, and a mark made later would write it back."""
    key, name = _key_of(lead), str((lead.get("company") or {}).get("name") or "")
    if memory.is_erased_company(store, key, name):
        return "", "", {}
    return key, name, facts_of(run, lead)


def _facts_json(facts: Any) -> str:
    return json.dumps(facts, ensure_ascii=False, sort_keys=True)


def _event(row: sqlite3.Row) -> MarkEvent:
    values = dict(row)
    facts = json.loads(values.pop("facts_json") or "{}")
    if is_file_note(facts.get("sector")):       # kept as a sector by an earlier version
        facts["sector"] = ""
    return MarkEvent(facts=facts, **values)


def history(store: Store, *, run_id: str = "", lead_id: str = "", company_key: str = "") -> list[MarkEvent]:
    """Every mark event, oldest first; narrowed by whichever of the three is given."""
    given = [(column, value) for column, value in
             (("run_id", run_id), ("lead_id", lead_id), ("company_key", company_key)) if value]
    where = " WHERE " + " AND ".join(f"{column}=?" for column, _ in given) if given else ""
    rows = store.rows(f"SELECT * FROM mark_events{where} ORDER BY id", tuple(value for _, value in given))
    return [_event(row) for row in rows]


def current(store: Store, run_id: str = "") -> list[MarkEvent]:
    """The newest event of every marked lead (of one run, or of all), oldest first; a withdrawn mark is not in it."""
    latest = f"SELECT MAX(id) FROM mark_events{' WHERE run_id=?' if run_id else ''} GROUP BY run_id, lead_id"
    args = (run_id,) if run_id else ()
    rows = store.rows(f"SELECT * FROM mark_events WHERE id IN ({latest}) AND mark != ? ORDER BY id", (*args, WITHDRAWN))
    return [_event(row) for row in rows]


T = TypeVar("T")


def judgements(rows: Iterable[tuple[str, str, str, T]]) -> dict[tuple[str, str], dict[str, T]]:
    """What the marks still say about each lead, one dial of its confidence at a time: for each dial a mark speaks about
    (``outcomes.label``), what came with the newest such mark since the last withdrawal. "Contacted" and "lost" say
    nothing about fit, so what was said before them stands. ``rows`` are ``(run_id, lead_id, mark, carried)`` in the order
    the marks were made; every marked lead is a key, also one whose marks judge nothing. The rules, a run's lessons, the
    source history and the evaluation kit all read marks through here."""
    out: dict[tuple[str, str], dict[str, T]] = {}
    for run_id, lead_id, mark, carried in rows:
        if not mark or mark == WITHDRAWN:
            out.pop((run_id, lead_id), None)
            continue
        out.setdefault((run_id, lead_id), {}).update({dial: carried for dial in DIALS if label(dial, mark) is not None})
    return out


def judging_of(events: Iterable[MarkEvent], dial: str) -> list[MarkEvent]:
    """Of ``events`` (oldest first), per lead the one that still says something about ``dial``, oldest first."""
    said = judgements((e.run_id, e.lead_id, e.mark, e) for e in events)
    return sorted((held[dial] for held in said.values() if dial in held), key=lambda event: event.id)


def judging(store: Store, dial: str, run_id: str = "") -> list[MarkEvent]:
    """``judging_of`` the stored history, of one run or of all."""
    return judging_of(history(store, run_id=run_id), dial)


def _standing(events: Iterable[MarkEvent]) -> MarkEvent | None:
    """Of one company's events (oldest first), the newest mark that still stands: of each of its leads the newest event,
    those taken back left out."""
    leads = {(event.run_id, event.lead_id): event for event in events}
    return max((e for e in leads.values() if e.mark != WITHDRAWN), key=lambda event: event.id, default=None)


def _standing_for(store: Store, key: str) -> MarkEvent | None:
    """``_standing`` of the company's stored events, read as the one row it is: a history is kept whole and grows."""
    row = store.row("SELECT * FROM mark_events WHERE mark!=? AND id IN (SELECT MAX(id) FROM mark_events WHERE company_key=? "
                    "GROUP BY run_id, lead_id) ORDER BY id DESC LIMIT 1", (WITHDRAWN, key))
    return _event(row) if row is not None else None


def reasons(store: Store, run_id: str) -> dict[str, str]:
    """``{lead_id: reason}`` of the run's leads whose current mark was given one."""
    return {event.lead_id: event.reason for event in current(store, run_id) if event.reason}


def _newest(store: Store, run_id: str, lead_id: str) -> MarkEvent | None:
    row = store.row("SELECT * FROM mark_events WHERE run_id=? AND lead_id=? ORDER BY id DESC LIMIT 1", (run_id, lead_id))
    return _event(row) if row is not None else None


def _append(store: Store, settings: Settings, run_id: str, lead_id: str, key: str, mark: str, reason: str, actor: str,
            facts: dict[str, Any], manifest: str) -> MarkEvent:
    ts = now_iso()
    with store.tx() as db:
        if settings.visitor:
            db.execute("DELETE FROM mark_events WHERE run_id=? AND lead_id=?", (run_id, lead_id))
        event_id = db.execute(
            "INSERT INTO mark_events(ts,run_id,lead_id,company_key,mark,reason,actor,facts_json,manifest) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (ts, run_id, lead_id, key, mark, reason, actor, _facts_json(facts), manifest)).lastrowid
    return MarkEvent(int(event_id or 0), ts, run_id, lead_id, key, mark, reason, actor, facts, manifest)


def record(store: Store, settings: Settings, run_id: str, lead_id: str, mark: str, *, reason: str = "",
           actor: str = "") -> MarkEvent:
    """Records one mark as a new event, makes it the lead's current one, and tells the company memory. A lead whose run result has been
    swept can still be marked if it was marked before: the company and its facts are carried forward.
    ``ValueError``: not a mark, or not a reason of it. ``UnknownLead``: no such lead."""
    if mark not in MARKS:
        raise ValueError(f"unknown mark: {mark}")
    if not reason_allowed(mark, reason):
        raise ValueError(f"not a reason of the mark {mark}")
    manifest = version_stamp(settings)[0]
    with store.tx():
        earlier = _newest(store, run_id, lead_id) if lead_id else None
        found = _stored_lead(store, run_id, lead_id)
        if found:
            key, name, facts = _about(store, *found)
        elif earlier:
            key, name, facts = earlier.company_key, "", earlier.facts
        else:
            raise UnknownLead(lead_id)
        event = _append(store, settings, run_id, lead_id, key, mark, reason, actor, facts, manifest)
        store.set_outcome(run_id, lead_id, mark)
        if key and memory.remembers(settings):
            memory.note_mark(store, key=key, name=name, run_id=run_id, mark=mark, reason=reason, event_id=event.id,
                             ts=event.ts)
        elif key:
            _left_unread(store, settings, event.id)
    _repropose(store, settings, run_id)
    return event


def _left_unread(store: Store, settings: Settings, event_id: int) -> None:
    """Memory is off, so nothing is written to it: only the first event it did not hear of is noted, for the next opening
    with it on. Never for a visitor, whose scout keeps no memory at all."""
    if not settings.visitor:
        store.write("INSERT OR IGNORE INTO meta(key,value) VALUES(?,?)", (_UNREAD, str(event_id)))


def tell_memory_what_it_missed(store: Store) -> None:
    """For ``Store``, opened with company memory on: the marks are the record, so what was marked or taken back while the
    memory was off is read into it once, now. Never raises: the workspace opens either way, and the next opening tries
    again."""
    try:
        if store.row("SELECT 1 FROM meta WHERE key=?", (_UNREAD,)) is None:
            return
        with store.tx() as db:      # the file's write lock: of two openers at once, one reads and the other finds it done
            noted = db.execute("SELECT value FROM meta WHERE key=?", (_UNREAD,)).fetchone()
            if noted is None:
                return
            since = int(noted["value"])
            companies: dict[str, list[MarkEvent]] = {}
            for event in history(store):
                if event.company_key:
                    companies.setdefault(event.company_key, []).append(event)
            runs: dict[str, dict[str, Any]] = {}
            for key, events in companies.items():
                if events[-1].id >= since:
                    _retell(store, key, events, since, runs)
            db.execute("DELETE FROM meta WHERE key=?", (_UNREAD,))
    except Exception as exc:  # noqa: BLE001 — whatever an old file holds, it opens; the type only, never a row's words
        log.error("what was marked while company memory was off was not read: %s", type(exc).__name__)


def _retell(store: Store, key: str, events: list[MarkEvent], since: int, runs: dict[str, dict[str, Any]]) -> None:
    """One company's marks into the memory, for events from ``since`` on. ``runs``: the stored runs read so far."""
    last = _standing(events)
    if last is None or last.id < since:             # something was taken back meanwhile
        told = [e.id for e in events] + [memory.seeded_mark_id(e.run_id, e.lead_id) for e in events]
        _take_back(store, key, told, events[-1].ts, last)
        return
    if last.run_id not in runs:
        runs[last.run_id] = store.get_run(last.run_id) or {}
    run = runs[last.run_id]
    leads = (run.get("result") or {}).get("leads") or []
    lead = next((found for found in leads if found.get("id") == last.lead_id), None)
    name = str((lead.get("company") or {}).get("name") or "") if lead else ""
    # nothing of an erased person is written back, and a snooze made after the mark stands
    if not memory.is_erased_company(store, key, name) and not memory.snoozed_after(store, key, last.ts):
        memory.note_mark(store, key=key, name=name, run_id=last.run_id, mark=last.mark, reason=last.reason,
                         event_id=last.id, ts=last.ts)


def _take_back(store: Store, key: str, event_ids: list[int], ts: str, last: MarkEvent | None) -> None:
    """Where one of ``event_ids`` set the company's state, it takes what ``last``, the newest mark still standing for it,
    says."""
    memory.note_withdrawal(store, key=key, event_ids=event_ids, ts=ts, mark=last.mark if last else "",
                           reason=last.reason if last else "", mark_id=last.id if last else 0)


def _repropose(store: Store, settings: Settings, run_id: str) -> None:
    """The marks changed, so what they suggest may have: outside the mark's own transaction, and never failing it."""
    from . import rules         # at call time: ``rules`` reads the marks
    run = store.row("SELECT website FROM runs WHERE id=?", (run_id,))
    if run is not None:
        rules.propose_quietly(store, settings, run["website"])


def withdraw(store: Store, settings: Settings, run_id: str, lead_id: str, *, actor: str = "") -> bool:
    """Takes the current mark of a lead back, as one more event. False when the lead has none."""
    manifest = version_stamp(settings)[0]
    with store.tx():
        if lead_id not in store.get_outcomes(run_id):
            return False
        earlier = _newest(store, run_id, lead_id)
        if earlier:
            key, facts = earlier.company_key, earlier.facts
        else:                                   # marked before there was a history
            found = _stored_lead(store, run_id, lead_id)
            key, _, facts = _about(store, *found) if found else ("", "", {})
        told = [row["id"] for row in store.rows("SELECT id FROM mark_events WHERE run_id=? AND lead_id=?",
                                                 (run_id, lead_id))] if key and memory.remembers(settings) else []
        event = _append(store, settings, run_id, lead_id, key, WITHDRAWN, "", actor, facts, manifest)
        store.write("DELETE FROM outcomes WHERE run_id=? AND lead_id=?", (run_id, lead_id))
        if key and memory.remembers(settings):
            _take_back(store, key, [*told, memory.seeded_mark_id(run_id, lead_id)], event.ts, _standing_for(store, key))
        elif key:
            _left_unread(store, settings, event.id)
    _repropose(store, settings, run_id)
    return True


def erase(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """``mark_events``'s erasure hook (``tables``): the name goes from the stored facts, and a company whose domain spells
    it loses the domain and the facts. (A sole trader named only in the company's name is ``memory.erase``'s.)"""
    changed = 0
    named, args = scrub.where("company_key", "facts_json")
    for row in db.execute(f"SELECT id, company_key, facts_json FROM mark_events WHERE {named}", args).fetchall():
        key = row["company_key"]
        try:
            facts = json.loads(row["facts_json"])
            cleaned = scrub(facts)
        except ValueError:                      # nothing can read it: it does not stay
            facts, cleaned = None, {}
        if registrable_domain(key) in domains and memory.spells_name(key, scrub):
            key, cleaned = "", {}
        if key != row["company_key"] or cleaned != facts:
            db.execute("UPDATE mark_events SET company_key=?, facts_json=? WHERE id=?",
                       (key, _facts_json(cleaned), row["id"]))
            changed += 1
    return changed
