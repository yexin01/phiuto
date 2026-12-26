"""The companies a workspace already knows, so that a later run finds new ones (docs/adr/0024).

A company is remembered by the address discovery keys it on (``urls.isolated_site``: its registrable domain, or its own
name on a hosting platform — the table ``company_memory``). It is written at delivery, from a run's
FINAL leads, and when the seller says something about it (``marks``); once, from what it had kept, for a workspace
written before there was a memory (``fill_from_history``). A later run takes none of them up: they are turned
away before anything is paid to assess them, and listed in its rejected set with why. The memory is one workspace's own,
never pooled, and a public scout neither reads nor writes it. A row holds a company's name and domain: no person, and no
organisation number.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import unicodedata
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .config import Settings
from .htmltext import _INVISIBLE
from .models import Lead, Rejected, RunOptions, now_iso
from .outcomes import MARKS
from .redact import without_personnummer
from .store import Store, names_company, was_erased_from
from .tables import KNOWN_DAYS, Scrub
from .urls import isolated_site, registrable_domain

log = logging.getLogger("phiuto.memory")

STATES = ("delivered", "customer", "dismissed", "snoozed")
# What a mark says about its company, by (mark, reason); a reason of "" is the mark whatever its reason. A mark that is
# not listed leaves the company "delivered": it is known, and that is all.
MARK_STATE: Mapping[tuple[str, str], str] = {
    ("won", ""): "customer",
    ("bad_fit", "already_customer"): "customer",
    ("bad_fit", ""): "dismissed",
    ("skip", ""): "dismissed",
}
# how a skipped company is reported: the rejected set's reason code and its sentence
_SKIPPED = {
    "delivered": ("already_delivered", "An earlier run already delivered this company to you."),
    "customer": ("already_known", "You marked this company as a customer."),
    "dismissed": ("already_known", "You dismissed this company."),
    "snoozed": ("already_known", "You snoozed this company until {until}."),
}
_NAME_CHARS = 200
# in ``meta``: when a workspace written before the memory was first opened by a version that keeps one, until the memory
# has been filled from what it had kept; "" from then on
_UPGRADE = "company_memory_due"


def state_of(mark: str, reason: str = "") -> str:
    """The state a mark puts its company in (``MARK_STATE``)."""
    return MARK_STATE.get((mark, reason)) or MARK_STATE.get((mark, ""), "delivered")


def company_key(domain_or_url: str) -> str:
    """What a company is remembered by — the same address discovery asks the known set with (``Company.domain``), in the
    same spelling: its registrable domain, or its own name on a hosting platform, whose customers are companies of their
    own. "" when there is none."""
    key = isolated_site(domain_or_url or "")        # no further folding: "straße.de" is not "strasse.de"
    return key if "." in key else ""


def _text(value: object) -> str:
    """A string of a stored result as it can be hashed and stored again (JSON may hold half of a surrogate pair), or ""."""
    return value.encode("utf-8", "replace").decode("utf-8") if isinstance(value, str) else ""


def stored_key(company: Mapping[str, Any]) -> str:
    """``company_key`` of a stored lead's company. A result written before a hosting platform's customers were told apart
    gives the platform as the domain ("wixsite.com"); its website still names the customer."""
    key = company_key(_text(company.get("domain")))
    site = company_key(_text(company.get("website")))
    return site if key and site.endswith("." + key) else key


def remembers(settings: Settings) -> bool:
    """Whether this server, for this run, keeps and reads company memory at all: never for a public visitor."""
    return settings.memory and not settings.visitor


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _name(name: str) -> str:
    return without_personnummer(" ".join(name.split())[:_NAME_CHARS])


def companies(store: Store, today: date | None = None) -> list[dict[str, Any]]:
    """Every remembered company, the latest heard of first. ``skipped``: whether a run started today would turn it away
    (false only for a snooze that has run out)."""
    day = (today or _today()).isoformat()
    rows = store.rows("SELECT company_key,name,state,until,first_run_id,last_run_id,last_seen FROM company_memory "
                      "ORDER BY last_seen DESC, company_key")
    return [{**dict(row), "skipped": row["state"] != "snoozed" or row["until"] > day} for row in rows]


class KnownDomains(set):
    """The registrable domains a run has taken up, which also answers for the companies the workspace remembers.

    Discovery asks ``domain in known`` before it takes a company up, on every path (search, register, list page, the
    seller's target list), so this is the one place a remembered company is turned away, before anything is paid to
    assess it. Such a domain is answered "known" without being added: it counts neither as a candidate nor towards the
    number discovery still has to find."""

    def __init__(self, seller_domain: str, remembered: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        super().__init__((seller_domain,))
        # read as discovery writes a domain today: a key stored in punycode is the same company
        self._remembered = {isolated_site(key) or key: row for key, row in (remembered or {}).items()}
        self._met: dict[str, Mapping[str, Any]] = {}       # in the order the run met them

    def __contains__(self, domain: object) -> bool:
        if super().__contains__(domain):
            return True
        row = self._remembered.get(domain) if isinstance(domain, str) else None
        if row is None:
            return False
        self._met[str(domain)] = row
        return True

    def skipped(self) -> list[Rejected]:
        """The remembered companies this run met and turned away, as entries of its rejected set."""
        out = []
        for domain, row in self._met.items():
            code, said = _SKIPPED.get(row["state"], _SKIPPED["delivered"])
            out.append(Rejected(company_name=row["name"] or domain, domain=domain, reason_code=code,  # type: ignore[arg-type]
                                reason=said.format(until=row["until"]), stage="memory"))
        return out


def known_companies(store: Store, settings: Settings, options: RunOptions, seller_domain: str) -> KnownDomains:
    """The set a run starts its discovery with: the seller's own domain, and every remembered company unless the run
    asks to see them again (``include_seen``), memory is switched off, or the run is a public scout's."""
    remembered: dict[str, Mapping[str, Any]] = {}
    if remembers(settings) and not options.include_seen:
        remembered = {row["company_key"]: row for row in companies(store) if row["skipped"]}
    return KnownDomains(seller_domain, remembered)


def _spellings(key: str, name: str, people: Iterable[str]) -> Iterator[str]:
    """Every name the company at ``key`` could be spelling: the people on its lead, every stretch of whole words of its
    name and of its domain's words (a genitive aside; a single word only where it is the whole name but its legal form,
    ``names_company``), and the domain's label cut in two, in either order ("lindqvistkarin")."""
    yield from people
    parts = re.split(r"[-_]+", key.split(".", 1)[0])
    for text in (name, " ".join(parts)):
        text = " ".join(unicodedata.normalize("NFKC", _INVISIBLE.sub("", text)).casefold().split())
        ends = [end.start() for end in re.finditer(r"(?<=\S)(?=(?:['\u2019:]?[sn])?(?!\w))", text)]
        for word in re.finditer(r"(?<!\w)(?=\S)", text):
            for stretch in (text[word.start():end] for end in ends if end > word.start()):
                if " " in stretch or names_company(text, stretch):
                    yield stretch
    label = "".join(parts)
    for cut in range(1, len(label)):
        yield from (f"{label[:cut]} {label[cut:]}", f"{label[cut:]} {label[:cut]}")


def is_erased_company(store: Store, key: str, name: str, people: Iterable[str] = ()) -> bool:
    """Whether the company at ``key`` is itself a person this server was asked to erase, so that ``erase`` would forget it
    whole: its name holds a name the index has at this domain, or its domain spells one. Asked before writing what no
    erasure has run over: the leads a run still holds, and a mark made afterwards on a stored lead. A stored name an
    erasure has already been through says so itself."""
    if was_erased_from(name):
        return True
    name = _name(name)          # no more of it than would be written, however long a page made it
    scrub = store.erased_scrub(_spellings(key, name, people), key)
    return scrub is not None and (scrub.is_company(name) or spells_name(key, scrub))


def is_erased_find(store: Store, name: str, domain: str) -> bool:
    """``is_erased_company`` for a company a search has just returned, of which there are hundreds: the exact name is
    asked of every index, the other spellings of this workspace's own (one read, ``Store.holds_erased``)."""
    key = company_key(domain)
    return store.is_erased(name, domain) or store.holds_erased(_spellings(key, _name(name), ()), key)


def remember_delivery(store: Store, settings: Settings, run_id: str, leads: Iterable[Lead]) -> int:
    """Remembers the companies a run delivered, and returns how many. A state the seller gave a company stays; a snooze
    that has run out ends here. Never raises a database error: a run that found its leads is not failed by the note
    about them."""
    if not remembers(settings):
        return 0
    now, day, written = now_iso(), _today().isoformat(), 0
    try:
        with store.tx() as db:
            for lead in leads:
                key = company_key(lead.company.domain)
                people = [p.name for p in (lead.person, *lead.buying_group) if p]
                # an erasure filed while the run was going never ran over these leads
                if not key or is_erased_company(store, key, lead.company.name, people):
                    continue
                written += store.write(
                    "INSERT INTO company_memory"
                    "(company_key,state,until,name,first_run_id,last_run_id,last_seen,source_mark_id) "
                    "VALUES(?,'delivered','',?,?,?,?,0) ON CONFLICT(company_key) DO UPDATE SET name=excluded.name, "
                    "last_run_id=excluded.last_run_id, last_seen=excluded.last_seen, "
                    "state=CASE WHEN state='snoozed' AND until<=? THEN 'delivered' ELSE state END, "
                    "until=CASE WHEN state='snoozed' AND until<=? THEN '' ELSE until END",
                    (key, _name(lead.company.name), run_id, run_id, now, day, day))
            store.erase_since(db, run_id, erase)        # a name erased while the run was going, wherever it was
    except sqlite3.Error as exc:
        log.error("the delivered companies were not remembered: %s", type(exc).__name__)
        return 0
    return written


def note_mark(store: Store, *, key: str, name: str, run_id: str, mark: str, reason: str, event_id: int,
              ts: str) -> None:
    """The latest thing the seller said about a company decides its state. For ``marks``, inside its transaction."""
    store.write(
        "INSERT INTO company_memory(company_key,state,until,name,first_run_id,last_run_id,last_seen,source_mark_id) "
        "VALUES(?,?,'',?,?,?,?,?) ON CONFLICT(company_key) DO UPDATE SET state=excluded.state, until='', "
        "last_seen=excluded.last_seen, source_mark_id=excluded.source_mark_id, "
        "name=CASE WHEN excluded.name='' THEN name ELSE excluded.name END",
        (key, state_of(mark, reason), _name(name), run_id, run_id, ts, event_id))


def note_withdrawal(store: Store, *, key: str, event_ids: list[int], ts: str, mark: str = "", reason: str = "",
                    mark_id: int = 0) -> None:
    """A withdrawn mark takes back what it said: the company takes what the newest mark still standing for it says
    (``mark``, ``reason``, ``mark_id``), and is "delivered" again where none does. Only where one of ``event_ids`` set
    the state, so a snooze since, or a company restored since, is left as it is. For ``marks``."""
    if event_ids:
        store.write("UPDATE company_memory SET state=?, until='', last_seen=?, source_mark_id=? "
                    f"WHERE company_key=? AND source_mark_id IN ({','.join('?' * len(event_ids))})",
                    (state_of(mark, reason), ts, mark_id, key, *event_ids))


def snoozed_after(store: Store, key: str, ts: str) -> bool:
    """Whether the company was snoozed later than ``ts``."""
    return store.row("SELECT 1 FROM company_memory WHERE company_key=? AND state='snoozed' AND last_seen>?",
                     (key, ts)) is not None


def seeded_mark_id(run_id: str, lead_id: str) -> int:
    """``source_mark_id`` of a row filled from a mark made before marks had a history: no event carries such a mark's id,
    so it is named by its lead, below zero, and taking the mark back still finds what it set."""
    return -1 - int.from_bytes(hashlib.sha256(f"{run_id}\x1f{lead_id}".encode()).digest()[:7], "big")


def note_upgrade(db: sqlite3.Connection) -> None:
    """For ``Store``, before it creates any table: a file that has runs and no company memory was written by a version
    that kept none. It is noted now, because once the table exists nothing tells such a file from a new one."""
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if {"runs", "meta"} <= tables and "company_memory" not in tables \
            and db.execute("SELECT 1 FROM meta WHERE key=?", (_UPGRADE,)).fetchone() is None:
        db.execute("INSERT OR IGNORE INTO meta(key,value) VALUES(?,?)", (_UPGRADE, now_iso()))


@dataclass
class _Kept:
    """What a workspace written before the memory had kept about one company."""

    first_run_id: str
    last_run_id: str
    name: str = ""
    names: set[str] = field(default_factory=set)        # every spelling, for the erasure index to be asked about
    people: set[str] = field(default_factory=set)
    last_seen: str = ""
    state: str = "delivered"
    marked_at: str = ""
    source_mark_id: int = 0


def _each_row(store: Store, table: str, columns: str, where: str, until: str) -> Iterator[sqlite3.Row]:
    """The rows one at a time, so that a value SQLite cannot decode costs its own row and no other."""
    for found in store.rows(f"SELECT rowid AS id FROM {table} WHERE {where} ORDER BY rowid", (until,)):
        try:
            row = store.row(f"SELECT {columns} FROM {table} WHERE rowid=?", (found["id"],))
        except sqlite3.Error as exc:
            log.warning("a row of %s could not be read: %s", table, type(exc).__name__)
            continue
        if row is not None:
            yield row


def _stored_leads(raw: str) -> list[tuple[str, str, str, list[str]]]:
    """``(lead id, company key, company name, people)`` of each lead of a stored result that names a company."""
    try:
        leads = json.loads(raw)["leads"]
    except (ValueError, TypeError, KeyError, RecursionError):
        return []
    out = []
    for lead in leads if isinstance(leads, list) else []:
        company = lead.get("company") if isinstance(lead, dict) else None
        key = stored_key(company) if isinstance(company, dict) else ""
        if not key:
            continue
        group = lead.get("buying_group")
        people = [lead.get("person"), *(group if isinstance(group, list) else [])]
        out.append((_text(lead.get("id")), key, _text(company.get("name")),
                    [_text(p.get("name")) for p in people if isinstance(p, dict)]))
    return out


def _kept_before(store: Store, until: str) -> dict[str, _Kept]:
    """By company: the leads of the finished runs made up to ``until`` that still have a result, and the marks made up to
    then, the newest mark of a company deciding its state. A row that cannot be read costs that row only."""
    marked: dict[str, dict[str, tuple[str, str]]] = {}          # run id → lead id → (when, mark)
    for row in _each_row(store, "outcomes", "run_id,lead_id,mark,ts", "ts<=?", until):
        if row["mark"] in MARKS:
            marked.setdefault(row["run_id"], {})[row["lead_id"]] = (str(row["ts"]), row["mark"])
    found: dict[str, _Kept] = {}
    for run in _each_row(store, "runs", "id,status,updated_at,result_json",
                         "result_json IS NOT NULL AND created_at<=?", until):
        run_id, marks = run["id"], marked.get(run["id"], {})
        if run["status"] != "done" and not marks:
            continue
        for lead_id, key, name, people in _stored_leads(run["result_json"]):
            delivered, mark = run["status"] == "done", marks.get(lead_id)
            if not (delivered or mark):
                continue
            kept = found.setdefault(key, _Kept(run_id, run_id))
            kept.name = name or kept.name
            kept.names.add(name)
            kept.people.update(people)
            if delivered:
                kept.last_run_id, kept.last_seen = run_id, max(kept.last_seen, str(run["updated_at"]))
            if mark:
                when, word = mark
                kept.last_seen = max(kept.last_seen, when)
                if when >= kept.marked_at:          # a mark of that version had no reason
                    kept.state, kept.marked_at = state_of(word), when
                    kept.source_mark_id = seeded_mark_id(run_id, lead_id)
    return found


def _unerased(store: Store, found: Mapping[str, _Kept]) -> dict[str, _Kept]:
    """Those of ``found`` that are not a person this server was asked to erase (``is_erased_company``)."""
    return {key: kept for key, kept in found.items()
            if not any(is_erased_company(store, key, name, kept.people) for name in kept.names)}


def _erasures(store: Store) -> int:
    return store.row("SELECT COUNT(*) AS n FROM erasure_index")["n"]


def fill_from_history(store: Store) -> int:
    """Once, for a workspace ``note_upgrade`` noted: the companies of its finished runs that still have a result, and what
    its marks said, are remembered as this version would have remembered them; returns how many rows were written. Nobody
    erased comes back, and a row already there stays. Never raises: the workspace opens either way, and until this has
    gone through, the next opening tries it again."""
    try:
        noted = store.row("SELECT value FROM meta WHERE key=?", (_UPGRADE,))
        if noted is None or not noted["value"]:
            return 0
        # read and asked about before the write lock is taken: a large file takes seconds, and others wait for that lock
        filed = _erasures(store)
        found = _unerased(store, _kept_before(store, str(noted["value"])))
        written = 0
        with store.tx() as db:      # the file's write lock: of two openers at once, one fills and the other finds it done
            if not db.execute("SELECT value FROM meta WHERE key=?", (_UPGRADE,)).fetchone()["value"]:
                return 0
            if _erasures(store) != filed:       # one was filed meanwhile, over rows that were not there yet
                found = _unerased(store, found)
            for key, kept in found.items():
                written += db.execute(
                    "INSERT OR IGNORE INTO company_memory"
                    "(company_key,state,until,name,first_run_id,last_run_id,last_seen,source_mark_id) "
                    "VALUES(?,?,'',?,?,?,?,?)", (key, kept.state, _name(kept.name), kept.first_run_id,
                                                 kept.last_run_id, kept.last_seen, kept.source_mark_id)).rowcount
            db.execute("UPDATE meta SET value='' WHERE key=?", (_UPGRADE,))
    except Exception as exc:  # noqa: BLE001 — whatever an old file holds, it opens; the type only, never a row's words
        log.error("the companies of earlier runs were not remembered: %s", type(exc).__name__)
        return 0
    return written


def forget(store: Store, domain: str) -> bool:
    """Restores a company: a later run may find it again. False when it is not remembered."""
    return store.write("DELETE FROM company_memory WHERE company_key=?", (company_key(domain),)) > 0


def snooze(store: Store, domain: str, until: date) -> bool:
    """Skips a remembered company until ``until``, from which day a run may find it again. False when it is not
    remembered; ``ValueError`` for a day that is not ahead, or further ahead than the memory is kept."""
    today = _today()
    if not today < until <= today + timedelta(days=KNOWN_DAYS):
        raise ValueError(f"a snooze ends on a day after today and within {KNOWN_DAYS} days")
    return store.write("UPDATE company_memory SET state='snoozed', until=?, last_seen=?, source_mark_id=0 "
                       "WHERE company_key=?", (until.isoformat(), now_iso(), company_key(domain))) > 0


def spells_name(key: str, scrub: Scrub) -> bool:
    """Whether a domain spells the erased name: its words are the company's name as ``names_company`` reads one
    ("karin-lindqvist.example"), or it writes it with the accents left out, run together or surname first
    ("ylvaqvarnstrom.example"). Comparing letters takes whole words or the whole label only: the name inside a longer word
    ("boekonomi.example" for a Bo Ek) is other words that share its letters, and a match forgets a company and what the
    seller said about it."""
    parts = re.split(r"[-_]+", key.split(".", 1)[0])
    words = " ".join(parts)
    if words and scrub.is_company(words):
        return True
    # ``slugs``: the erased name's words as an address may write them (``store._scrubber``)
    runs = [run for slug in getattr(scrub, "slugs", ()) for run in (slug, slug[-1:] + slug[:-1])]
    return any("".join(parts) == "".join(run)
               or (len(run) > 1 and any(tuple(parts[i:i + len(run)]) == run for i in range(len(parts))))
               for run in runs)


def erase(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """``company_memory``'s erasure hook (``tables``). The name loses the erased person's. A company that IS that person
    (their own domain, named after them: a sole trader) is forgotten whole, and its mark history loses the domain and
    the facts: there is no company left to remember once the person is out of it."""
    changed = 0
    named, args = scrub.where("company_key", "name")
    for row in db.execute(f"SELECT company_key, name FROM company_memory WHERE {named}", args).fetchall():
        key, name = row["company_key"], row["name"]
        cleaned = scrub(name)
        # ``domains`` are registrable domains (the store's reading); a platform's customer is under the platform's
        if registrable_domain(key) in domains and (scrub.is_company(name) or spells_name(key, scrub)):
            db.execute("DELETE FROM company_memory WHERE company_key=?", (key,))
            db.execute("UPDATE mark_events SET company_key='', facts_json='{}' WHERE company_key=?", (key,))
        elif cleaned != name:
            db.execute("UPDATE company_memory SET name=? WHERE company_key=?", (cleaned, key))
        else:
            continue
        changed += 1
    return changed
