"""Rules a workspace learns from its own marks, switched on by the seller and by nobody else (docs/adr/0031).

Code reads the marks, notices that several companies were marked the same way, and proposes a rule in plain words with the
marks behind it and what it would have done to past results. A proposal changes nothing. A rule the seller switches on is
read by the next run through the places a run already has (its "not for" lines, its competitors, its job titles, its
search angles), and switching it off puts the next run back as it was.

A rule holds a closed vocabulary only: a reason code, a size band, a country code, a screened sector label or job title,
a company's domain and name. Never a person's name, never a title tied to one company, never a sentence a page or a model
wrote. No model is asked anything here, a rule is read from one workspace's database alone, and a public scout neither
proposes nor reads one.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import marks, memory, namesafe, untrusted
from .config import Settings
from .geo import canonical_market, target_countries, whole_countries
from .models import Company, Criterion, GoalSpec, Person, Rejected, RunOptions, now_iso
from .outcomes import POSITIVE, label
from .redact import without_personnummer
from .seed import Exclusions
from .store import Store
from .strategy import NOT_FOR_PREFIX, SEGMENT_CRITERION_PREFIX
from .tables import Scrub
from .urls import registrable_domain

log = logging.getLogger("phiuto.rules")

KINDS = ("disqualifier", "persona_title", "lookalike_seed", "competitor")
PROPOSED, ACTIVE, RETIRED = "proposed", "active", "retired"
RULE_STAGE = "rule"                 # ``Rejected.stage`` of a company a rule turned away
# the words ``understand.compile_goal`` puts before a "not for" line, how many it puts in a goal and how it asks for one
# to be judged; a rejection for such a line starts with the words
NOT_FOR_TEXT = "Is NOT this kind of company: "
_NOT_FOR_LINES = 4
_NOT_FOR_HINT = "pass when nothing on the site suggests it; fail only on explicit evidence"
_SKIPPED = "Skipped because of your rule."
_NOTE = "Your rule: "               # how a goal says a rule applied, and how an erasure finds the goals a rule wrote into

# How many separate companies must have been marked the same way before it is a pattern: two can be the accident of one
# search.
MIN_BAD_FIT = 3
MIN_WRONG_PERSON = 3
MIN_WON = 3
# A rate read from fewer judged companies than this says nothing. The same floor the evaluation ratchet asks of its
# labelled cases (docs/adr/0028), repeated here because nothing a run executes may import the evaluation code.
MIN_CASES_TO_JUDGE = 30
# "They are a competitor" is the seller's own statement about that one company, so one mark says all there is to say.
MIN_COMPETITOR = 1
# Each lookalike rule adds one paid search to the first wave, so how many run is bounded.
MAX_LOOKALIKE_ANGLES = 2
_PREVIEW_RUNS = 50                  # the newest finished runs a preview replays
_SHOWN = 20                         # companies a preview names one by one

_DIMENSION = {"wrong_sector": "sector", "too_small": "size_band", "too_big": "size_band", "wrong_geo": "country"}
_BANDS = ("1-9", "10-49", "50-249", "250+")
# The bound a band gives. "Too small", said of companies with 10-49 employees, means fewer than 50; "too big" means 10 or
# more. Said of the largest (too small) or smallest (too big) band it names no bound, so nothing is proposed from it.
_TOO_SMALL = {"1-9": 10, "10-49": 50, "50-249": 250}
_TOO_BIG = {"10-49": 10, "50-249": 50, "250+": 250}
# who may take the place of a contact whose title a rule names
_STAND_IN = {"decision_maker": 0, "influencer": 1, "sponsor": 2}
_PHRASE = re.compile(r"[\w&/(),.' -]{2,60}")
_PHRASE_WORDS = 8                   # as long as a sector label the mark history keeps
_AT_A_COMPANY = re.compile(r"(?<!\w)(at|på|hos|bei|chez)(?!\w)|@", re.IGNORECASE)
# how ``understand.compile_goal`` words what a run asks of a company's sector and size
_SECTORS_ASKED = "Operates in one of these sectors: "
_SIZE_ASKED = re.compile(r"Has roughly (\d+)(?:–(\d+)|\+) employees")


class UnknownRule(LookupError):
    """No rule of this id in this workspace."""


class WrongState(ValueError):
    """The rule is not in a state this can be done from."""


@dataclass(frozen=True)
class Rule:
    id: int
    kind: str                       # one of KINDS
    ident: str                      # what makes it the same rule when the marks are read again
    value: dict[str, str]           # closed fields per kind, see the module docstring
    state: str                      # PROPOSED, ACTIVE or RETIRED
    source_mark_ids: list[int]
    created_at: str
    decided_at: str
    preview: dict[str, Any]         # ``preview_of`` when it was proposed

    @property
    def phrase(self) -> str:
        """A disqualifier as a "not for" line says it."""
        reason, value = self.value.get("reason", ""), self.value.get("value", "")
        if reason == "wrong_sector":
            return f"a company in the sector {value}"
        if reason == "too_small":
            return f"a company with fewer than {_TOO_SMALL[value]} employees"
        if reason == "too_big":
            return f"a company with {_TOO_BIG[value]} or more employees"
        return f"a company based in {canonical_market(value) or value}"

    @property
    def sentence(self) -> str:
        """The rule in the words the seller reads."""
        if self.kind == "disqualifier":
            return f"Skip {self.phrase}."
        if self.kind == "persona_title":
            return f"Do not approach people titled “{self.value['title']}”."
        if self.kind == "competitor":
            return f"Count {self.value['name']} as a competitor."
        size = f", {self.value['size_band']} employees" if self.value.get("size_band") else ""
        where = f", in {canonical_market(self.value['country']) or self.value['country']}" if self.value.get("country") else ""
        return f"Search for more companies like those you took further: sector {self.value['sector']}{size}{where}."


def enabled(settings: Settings) -> bool:
    """A public scout neither proposes nor reads a rule, whatever ``PHIUTO_RULES`` says."""
    return settings.rules and not settings.visitor


# ── reading the table ────────────────────────────────────────────────────────

def _rule(row: sqlite3.Row) -> Rule:
    return Rule(id=row["id"], kind=row["kind"], ident=row["ident"], value=json.loads(row["value_json"]),
                state=row["state"], source_mark_ids=json.loads(row["source_mark_ids"]), created_at=row["created_at"],
                decided_at=row["decided_at"], preview=json.loads(row["preview_json"]))


def listed(store: Store) -> list[Rule]:
    return [_rule(row) for row in store.rows("SELECT * FROM rules ORDER BY id")]


_MOVES = {"activate": ((PROPOSED, RETIRED), ACTIVE), "retire": ((ACTIVE,), RETIRED), "dismiss": ((PROPOSED,), RETIRED)}


def decide(store: Store, rule_id: int, action: str) -> Rule:
    """The seller's word on a rule: ``activate``, ``retire`` (an active one) or ``dismiss`` (a proposal). Saying what
    already holds is not an error. ``UnknownRule`` / ``WrongState`` otherwise."""
    sources, target = _MOVES[action]
    with store.tx() as db:
        row = db.execute("SELECT state FROM rules WHERE id=?", (rule_id,)).fetchone()
        if row is None:
            raise UnknownRule(rule_id)
        if row["state"] != target:
            if row["state"] not in sources:
                raise WrongState(f"You cannot {action} a rule that is {row['state']}.")
            db.execute("UPDATE rules SET state=?, decided_at=? WHERE id=?", (target, now_iso(), rule_id))
    return next(rule for rule in listed(store) if rule.id == rule_id)


def view(store: Store) -> list[dict[str, Any]]:
    """Every rule as the page shows it, with the companies whose marks it was read from."""
    events = {event.id: event for event in marks.history(store)}
    return [{"id": rule.id, "kind": rule.kind, "state": rule.state, "sentence": rule.sentence, "value": rule.value,
             "created_at": rule.created_at, "decided_at": rule.decided_at, "preview": rule.preview,
             "evidence": [{"company": e.company_key, "mark": e.mark, "reason": e.reason}
                          for e in (events.get(i) for i in rule.source_mark_ids) if e]}
            for rule in listed(store)]


# ── proposing ────────────────────────────────────────────────────────────────

@dataclass
class _Candidate:
    kind: str
    ident: str
    value: dict[str, str]
    mark_ids: list[int]


class _Runs:
    """The stored runs a proposal reads, each parsed once."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self._runs: dict[str, dict[str, Any]] = {}

    def run(self, run_id: str) -> dict[str, Any]:
        if run_id not in self._runs:
            self._runs[run_id] = self._store.get_run(run_id) or {}
        return self._runs[run_id]

    def lead(self, run_id: str, lead_id: str) -> dict[str, Any] | None:
        leads = (self.run(run_id).get("result") or {}).get("leads") or []
        return next((lead for lead in leads if lead.get("id") == lead_id), None)


def _case_key(event: marks.MarkEvent) -> str:
    return event.company_key or f"{event.run_id}/{event.lead_id}"


def _latest(events: Sequence[marks.MarkEvent], dial: str) -> list[marks.MarkEvent]:
    """Each company's newest mark that judges ``dial``, in whichever run: what was said of it last replaces what was said
    before, and a later "contacted" says nothing about whether it fits."""
    return list({_case_key(event): event for event in events if label(dial, event.mark) is not None}.values())


def _screened(text: object) -> str:
    """A short label that may go on the seller's screen and into a search brief, or ""."""
    text = " ".join(str(text or "").split())
    if (not _PHRASE.fullmatch(text) or len(text.split()) > _PHRASE_WORDS or namesafe.has_contact(text)
            or namesafe.has_name(text) or untrusted.reads_as_instruction(text)):
        return ""
    return without_personnummer(text)


def _norm(title: str) -> str:
    return " ".join(re.sub(r"[^\w&]+", " ", title.casefold()).split())


def _matches(title: str, phrase: str) -> bool:
    """A one-word phrase ("manager") must be the whole title; a longer one may be part of it ("Group IT Manager")."""
    words, wanted = _norm(title), _norm(phrase)
    return bool(wanted) and (words == wanted or (" " in wanted and f" {wanted} " in f" {words} "))


def _job_title(lead: dict[str, Any]) -> str:
    """The contact's job title as a phrase that names no person and no company, or ""."""
    person, company = lead.get("person") or {}, lead.get("company") or {}
    title = _screened(person.get("title"))
    if not title or _AT_A_COMPANY.search(title):
        return ""
    theirs = (namesafe.name_tokens(str(person.get("name") or ""))
              | namesafe.name_tokens(str(company.get("name") or "")))
    return "" if theirs & namesafe.name_tokens(title) else title


def _says_against(runs: _Runs, run_id: str, country: str) -> bool:
    """Whether "wrong geography", said in this run, speaks against ``country`` itself: the run's goal is still on file
    (retention takes it long before the marks), every place in it is one the geo table reads, it looked somewhere else
    too, and it did not ask for a part of ``country`` alone, where the words mean the wrong part."""
    places = list((runs.run(run_id).get("goal") or {}).get("geographies") or [])
    searched = target_countries(places)
    return (all(target_countries([place]) for place in places) and any(code != country for code in searched)
            and (country not in searched or country in whole_countries(places)))


def _takes_away(criteria: Iterable[dict[str, Any]], reason: str, value: str) -> bool:
    """Whether a disqualifier turns away what these goal criteria ask for: a sector asked for, or every size asked
    for. Countries are ``_says_against``."""
    for criterion in criteria:
        text = str(criterion.get("text") or "")
        if reason == "wrong_sector" and criterion.get("id") == "C-sector":
            listed = text.removeprefix(_SECTORS_ASKED).casefold()
            return f", {value.casefold()}, " in f", {listed}, "
        if reason in ("too_small", "too_big") and criterion.get("id") == "C-size":
            asked = _SIZE_ASKED.fullmatch(text)
            if asked and reason == "too_small":
                return asked[2] is not None and int(asked[2]) < _TOO_SMALL[value]
            return bool(asked) and int(asked[1]) >= _TOO_BIG[value]
    return False


def _can_filter(runs: _Runs, run_id: str, reason: str, value: str) -> bool:
    """Whether "wrong sector" or "too small" or "too big", said in this run, can become a rule: the run's goal is still
    on file, as for a country, and did not ask for what the rule would take away. A size the run only read off the
    seller's site may be corrected: that is what the mark is for."""
    goal = runs.run(run_id).get("goal")
    asked = [c for c in (goal or {}).get("criteria") or [] if c.get("id") != "C-size" or c.get("status") == "stated"]
    return bool(goal) and not _takes_away(asked, reason, value)


def _disqualifiers(runs: _Runs, latest: Sequence[marks.MarkEvent]) -> Iterable[_Candidate]:
    groups: dict[tuple[str, str], list[tuple[str, marks.MarkEvent]]] = {}
    for event in latest:
        dimension = _DIMENSION.get(event.reason) if event.mark == "bad_fit" else None
        value = str(event.facts.get(dimension) or "") if dimension else ""
        if dimension == "sector":
            value = _screened(value)
        if value:
            groups.setdefault((event.reason, value.casefold()), []).append((value, event))
    for (reason, key), members in groups.items():
        value, events = members[0][0], [event for _value, event in members]
        if (reason == "too_small" and value not in _TOO_SMALL) or (reason == "too_big" and value not in _TOO_BIG):
            continue                                    # the band gives no bound
        if reason == "wrong_geo":
            events = [event for event in events if _says_against(runs, event.run_id, value)]
        else:
            events = [event for event in events if _can_filter(runs, event.run_id, reason, value)]
        if len(events) < MIN_BAD_FIT:
            continue
        yield _Candidate("disqualifier", f"{reason}:{key}", {"reason": reason, "value": value},
                         [event.id for event in events])


def _personas(runs: _Runs, events: Sequence[marks.MarkEvent]) -> Iterable[_Candidate]:
    groups: dict[str, dict[str, tuple[str, int]]] = {}
    for event in events:
        lead = runs.lead(event.run_id, event.lead_id) if event.mark == "wrong_person" else None
        title = _job_title(lead) if lead else ""
        if title:
            groups.setdefault(_norm(title), {})[_case_key(event)] = (title, event.id)
    for ident, companies in groups.items():
        if len(companies) >= MIN_WRONG_PERSON:
            said = list(companies.values())
            yield _Candidate("persona_title", ident, {"title": said[0][0]}, sorted(mark for _title, mark in said))


def _lookalikes(latest: Sequence[marks.MarkEvent]) -> Iterable[_Candidate]:
    groups: dict[str, list[tuple[str, marks.MarkEvent]]] = {}
    for event in latest:
        sector = _screened(event.facts.get("sector")) if event.mark in POSITIVE["company_fit"] else ""
        if sector:
            groups.setdefault(sector.casefold(), []).append((sector, event))
    for ident, members in groups.items():
        if len(members) < MIN_WON:
            continue
        shared = {}
        for fact in ("size_band", "country"):           # only what every one of them has in common
            found = {str(event.facts.get(fact) or "") for _sector, event in members}
            shared[fact] = found.pop() if len(found) == 1 else ""
        yield _Candidate("lookalike_seed", ident, {"sector": members[0][0], **shared},
                         [event.id for _sector, event in members])


def _competitors(store: Store, runs: _Runs, latest: Sequence[marks.MarkEvent]) -> Iterable[_Candidate]:
    named = [e for e in latest if e.mark == "bad_fit" and e.reason == "competitor" and e.company_key]
    remembered = {c["company_key"]: c["name"] for c in memory.companies(store)} if named else {}
    for event in named:
        lead = runs.lead(event.run_id, event.lead_id) or {}
        # the workspace's own record of the name first: an erasure cleans that before it reaches the stored runs
        name = str(remembered.get(event.company_key) or (lead.get("company") or {}).get("name") or "")
        name = " ".join(name.split())
        # a sole trader trading under their own name is a person, and a rule names none
        if not namesafe.looks_personal(name, event.company_key) and _screened(name):
            yield _Candidate("competitor", event.company_key, {"domain": event.company_key, "name": name}, [event.id])


def _delivered(store: Store) -> dict[str, dict[str, Any]]:
    """The companies the newest finished runs delivered, one stored lead per company."""
    out: dict[str, dict[str, Any]] = {}
    for row in store.rows("SELECT id, result_json FROM runs WHERE status='done' AND result_json IS NOT NULL "
                          "ORDER BY created_at DESC, id LIMIT ?", (_PREVIEW_RUNS,)):
        try:
            leads = json.loads(row["result_json"]).get("leads") or []
        except (ValueError, AttributeError):
            continue
        for lead in leads:
            domain = str((lead.get("company") or {}).get("domain") or "")
            out.setdefault(memory.company_key(domain) or f"{row['id']}/{lead.get('id')}", lead)
    return out


def _excluded(value: dict[str, str], facts: dict[str, Any]) -> bool:
    """Whether a disqualifier turns away a company with these facts. An unknown fact fails nothing."""
    reason, wanted = value["reason"], value["value"]
    if reason == "wrong_sector":
        return str(facts.get("sector") or "").casefold() == wanted.casefold()
    if reason == "wrong_geo":
        return facts.get("country") == wanted
    band = facts.get("size_band")
    if band not in _BANDS:
        return False
    at, bound = _BANDS.index(band), _BANDS.index(wanted)
    return at <= bound if reason == "too_small" else at >= bound


def _on_file(value: dict[str, str], facts: dict[str, Any]) -> str:
    """What is on file that a disqualifier turned a company away on: the register's figure, else their own site's, and
    for a country, when neither states one, the domain's ending."""
    if value["reason"] == "wrong_sector":
        return f"their sector on file is {facts['sector']}"
    if value["reason"] == "wrong_geo":
        return f"the country on file for them is {canonical_market(facts['country']) or facts['country']}"
    return f"their head count on file is in the {facts['size_band']} band"


def _affects(kind: str, value: dict[str, str], facts: dict[str, Any], title: str) -> bool:
    if kind == "disqualifier":
        return _excluded(value, facts)
    if kind == "persona_title":
        return _matches(title, value["title"])
    if kind == "lookalike_seed":
        return (str(facts.get("sector") or "").casefold() == value["sector"].casefold()
                and all(not value.get(k) or facts.get(k) == value[k] for k in ("size_band", "country")))
    return False                    # a competitor rule turns nobody away


def preview_of(kind: str, value: dict[str, str], delivered: dict[str, dict[str, Any]],
               events: Sequence[marks.MarkEvent]) -> dict[str, Any]:
    """What the rule would have touched among the companies past runs delivered or the seller marked. The ones the
    seller marked well are named one by one: they are what the rule would cost."""
    dial = "person_identification" if kind == "persona_title" else "company_fit"
    marked = {_case_key(event): event for event in _latest(events, dial)}
    cases = {key: (marks.facts_of({}, lead), str((lead.get("person") or {}).get("title") or ""))
             for key, lead in delivered.items()}
    for key, event in marked.items():       # a marked company whose result was swept still has its facts
        cases.setdefault(key, (event.facts, ""))
    hit = [key for key, (facts, title) in cases.items() if _affects(kind, value, facts, title)]
    # "already a customer" is a bad fit as a lead only: the company is the very kind the seller sells to, so a rule
    # that turns it away costs what turning away a good mark does (``history`` reads it the same way)
    customers = {key for key, event in marked.items() if event.reason == "already_customer"}
    judged = {key: key in customers or label(dial, event.mark) for key, event in marked.items()}
    good = sorted(key for key in hit if judged.get(key) is True)
    return {"companies": len(cases), "affected": len(hit), "marked_good_count": len(good),
            "marked_good": [{"company": key, "mark": "already_customer" if key in customers else marked[key].mark}
                            for key in good[:_SHOWN]],
            "marked_bad_count": sum(1 for key in hit if judged.get(key) is False),
            "judged": len(judged), "too_few": len(judged) < MIN_CASES_TO_JUDGE}


def propose(store: Store, settings: Settings) -> list[Rule]:
    """Brings the proposals up to date with the marks: a new pattern is proposed, a pending one is counted again, and
    one the marks no longer support is withdrawn. A rule the seller has decided on is left alone, so one they dismissed
    or switched off is not offered again. Returns the pending proposals."""
    if not enabled(settings):
        return []
    # nothing to say takes no write lock: this runs at the end of every run
    if not marks.current(store) and not any(rule.state == PROPOSED for rule in listed(store)):
        return []
    # read and written in one transaction: an erasure rewrites these same tables, and a proposal worked out from what
    # it has since taken a name out of must not be written back over it
    with store.tx() as db:
        runs = _Runs(store)
        events = marks.current(store)
        latest = _latest(events, "company_fit")
        found = {(c.kind, c.ident): c for c in (*_disqualifiers(runs, latest), *_personas(runs, events),
                                               *_lookalikes(latest), *_competitors(store, runs, latest))}
        known = {(rule.kind, rule.ident): rule for rule in listed(store)}
        pending = [c for key, c in found.items() if key not in known or known[key].state == PROPOSED]
        delivered = _delivered(store) if pending else {}
        for key, rule in known.items():
            if rule.state == PROPOSED and key not in found:
                db.execute("DELETE FROM rules WHERE id=?", (rule.id,))
        for c in pending:
            preview = preview_of(c.kind, c.value, delivered, events)
            db.execute("INSERT INTO rules(kind,ident,value_json,state,source_mark_ids,created_at,preview_json) "
                       "VALUES(?,?,?,?,?,?,?) ON CONFLICT(kind,ident) DO UPDATE SET value_json=excluded.value_json, "
                       "source_mark_ids=excluded.source_mark_ids, preview_json=excluded.preview_json",
                       (c.kind, c.ident, json.dumps(c.value, ensure_ascii=False, sort_keys=True), PROPOSED,
                        json.dumps(c.mark_ids), now_iso(), json.dumps(preview, ensure_ascii=False, sort_keys=True)))
    return [rule for rule in listed(store) if rule.state == PROPOSED]


def propose_quietly(store: Store, settings: Settings) -> None:
    """``propose`` for the callers whose own work must not fail on it (recording a mark, finishing a run)."""
    try:
        propose(store, settings)
    except Exception as exc:        # noqa: BLE001 — a proposal is extra: by type, its message can quote a stored row
        log.warning("rules could not be proposed: %s", type(exc).__name__)


# ── applying ─────────────────────────────────────────────────────────────────

@dataclass
class Applied:
    """The rules one run works under. Empty when rules are off, and for a public scout."""

    rules: list[Rule] = field(default_factory=list)
    asked: list[str] = field(default_factory=list)     # the job titles the seller asked for on this run

    def _of(self, kind: str) -> list[Rule]:
        return [rule for rule in self.rules if rule.kind == kind]

    def options(self, options: RunOptions) -> RunOptions:
        """``options`` as ``compile_goal`` should read them. A copy for that one call: the run's stored options, and the
        playbook key made from them, stay as the seller wrote them."""
        if not self._of("competitor"):
            return options
        return options.model_copy(update={
            "competitors": [*options.competitors, *(rule.value["name"] for rule in self._of("competitor"))]})

    def rivals(self, goal: GoalSpec, company: Company) -> GoalSpec:
        """``goal`` as ``company`` is looked at: without the competitors that are that company itself, by its name or
        domain, or for one a rule put there, by the address the rule holds. Nobody is found "using" itself."""
        own = {rule.value["name"] for rule in self._of("competitor")
               if rule.value["domain"] == memory.company_key(company.domain)}
        others = [name for name in goal.competitors if name not in own
                  and not Exclusions(GoalSpec.model_construct(exclusions=[name])).hit(company.name, company.domain)]
        return goal if len(others) == len(goal.competitors) else goal.model_copy(update={"competitors": others})

    def _add_lines(self, goal: GoalSpec) -> None:
        """Puts each disqualifier into the goal as a "not for" line, after the ones it already has, so that a company
        those turn away anyway is still counted as theirs and not the rule's. With every line taken, a rule takes the
        place of one the model only inferred, never of one that was stated."""
        lines = [c for c in goal.criteria if c.id.startswith(NOT_FOR_PREFIX)]
        rest = [c for c in goal.criteria if not c.id.startswith(NOT_FOR_PREFIX)]
        for rule in self._of("disqualifier"):
            text = NOT_FOR_TEXT + rule.phrase
            if text.casefold() in {c.text.casefold() for c in lines}:
                continue
            if len(lines) >= _NOT_FOR_LINES:
                guess = next((c for c in reversed(lines) if c.status == "inferred"), None)
                if guess is None:
                    continue
                lines.remove(guess)
            lines.append(Criterion(id=NOT_FOR_PREFIX, kind="hard", status="stated", text=text, test_hint=_NOT_FOR_HINT))
        at = next((i for i, c in enumerate(rest)
                   if c.id == "C-size" or c.id.startswith(SEGMENT_CRITERION_PREFIX)), len(rest))
        numbered = [c.model_copy(update={"id": f"{NOT_FOR_PREFIX}{i}"}) for i, c in enumerate(lines, 1)]
        goal.criteria = [*rest[:at], *numbered, *rest[at:]]

    def settle(self, goal: GoalSpec, options: RunOptions) -> None:
        """Writes the rules into a compiled goal: the "not for" lines, the job titles no longer searched for (one the
        seller asked for on this run stays), and in words which rules apply and which a limit left out."""
        if not self.rules:
            return
        self.asked = list(options.persona_titles)
        if self._of("disqualifier"):
            self._add_lines(goal)
        avoid = [rule.value["title"] for rule in self._of("persona_title")]
        asked = {_norm(title) for title in self.asked}
        for role in goal.persona if avoid else ():
            role.titles = [t for t in role.titles if _norm(t) in asked or not any(_matches(t, p) for p in avoid)]
        tested = {c.text.casefold() for c in goal.criteria if c.id.startswith(NOT_FOR_PREFIX)}
        searching = {rule.id for rule in self._of("lookalike_seed")[:MAX_LOOKALIKE_ANGLES]}
        for rule in self.rules:
            # a competitor is not named here: the note is also said in the run's events, which an erasure does not rewrite
            said = "A company you marked as a competitor is counted as one." if rule.kind == "competitor" else rule.sentence
            note = f"{_NOTE}{said}"
            if rule.kind == "disqualifier":
                if (NOT_FOR_TEXT + rule.phrase).casefold() not in tested:
                    note += (" It did not fit among the “not for” lines put to the model, so only the facts on file are "
                             "checked against it.")
                if (rule.value["reason"] == "wrong_geo"
                        and target_countries(goal.geographies) == [rule.value["value"]]):
                    note += " This run searches nowhere else, so it will turn away what the facts place there."
            elif rule.kind == "persona_title" and any(_matches(t, rule.value["title"]) for t in self.asked):
                note += " You asked for that title on this run, so it is still approached."
            elif rule.kind == "lookalike_seed" and rule.id not in searching:
                note += f" Left out of this run: only {MAX_LOOKALIKE_ANGLES} such rules add a search."
            if note not in goal.assumptions:
                goal.assumptions.append(note)
            self._say_what_it_takes_away(goal, rule)

    @staticmethod
    def _say_what_it_takes_away(goal: GoalSpec, rule: Rule) -> None:
        """A rule switched on stands, also against what this run asks for: the plan then says so."""
        if rule.kind != "disqualifier":
            return
        reason = rule.value["reason"]
        if _takes_away([c.model_dump() for c in goal.criteria], reason, rule.value["value"]):
            what = "a sector" if reason == "wrong_sector" else "every company size"
            said = f"“{rule.sentence}” is on and takes away {what} this run asks for."
            if said not in goal.assumptions:
                goal.assumptions.append(said)

    def angles(self, goal: GoalSpec) -> list[str]:
        """The search angles the lookalike rules add to the first wave. The words "similar to these good matches" are
        what ``seed.angle_origin`` files their yield under."""
        out = []
        for rule in self._of("lookalike_seed")[:MAX_LOOKALIKE_ANGLES]:
            # their country, when this run searches it; never a market the run does not
            country = rule.value.get("country", "")
            where = (canonical_market(country) if country in whole_countries(goal.geographies) else None)
            where = where or " / ".join(goal.geographies)
            size = f", with roughly {rule.value['size_band']} employees" if rule.value.get("size_band") else ""
            out.append(f"Companies in {where}, sector {rule.value['sector']}{size}, similar to these good matches the "
                       "seller has taken further before. Companies already contacted are not wanted.")
        return out

    def check(self, company: Company) -> Rejected | None:
        """The rejection, when the facts on file say a disqualifier applies. In code, so the model's cap on "not for"
        lines and its reading of a page have no say in it."""
        ruled = self._of("disqualifier")
        if not ruled:
            return None
        facts = marks.facts_of({}, {"company": company.model_dump()})
        for rule in ruled:
            if _excluded(rule.value, facts):
                return Rejected(company_name=company.name, domain=company.domain,
                                reason_code="failed_hard_criterion", stage=RULE_STAGE,
                                reason=f"{NOT_FOR_TEXT}{rule.phrase} — {_on_file(rule.value, facts)}. {_SKIPPED}")
        return None

    def label(self, rejected: Rejected) -> Rejected:
        """A rejection the model made on a rule's own "not for" line, marked as the rule's. The reason keeps starting
        with the criterion's words, which is how the next wave is told what went wrong."""
        said = rejected.reason.casefold()
        if rejected.stage != RULE_STAGE and any(said.startswith(f"{NOT_FOR_TEXT}{rule.phrase} —".casefold())
                                                for rule in self._of("disqualifier")):
            return rejected.model_copy(update={"stage": RULE_STAGE, "reason": f"{rejected.reason} {_SKIPPED}"})
        return rejected

    def prefer_owner(self, owner: Person | None, group: list[Person]) -> tuple[Person | None, list[Person], str]:
        """``(contact, colleagues, note)``: a contact whose title a rule names gives way to a colleague who suits, one
        with a published route first. Nobody is hidden: without such a colleague the contact stays, and the note says so."""
        avoid = [rule.value["title"] for rule in self._of("persona_title")]

        def ruled(person: Person) -> bool:
            # a title asked for on this run stays here too, as it does among the titles searched for (``settle``)
            return (any(_matches(person.title, phrase) for phrase in avoid)
                    and not any(_matches(person.title, title) for title in self.asked))

        if owner is None or not ruled(owner):
            return owner, group, ""
        others = sorted((p for p in group if p.relation in _STAND_IN and not ruled(p)),
                        key=lambda p: (p.contact_route is None, _STAND_IN[p.relation]))
        if not others:
            return owner, group, (f"Your rule says not to approach a {owner.title}; the pages name nobody else suited, "
                                  "so this contact is listed.")
        chosen = others[0]
        return (chosen, [owner, *(p for p in group if p.id != chosen.id)],
                f"Your rule puts the {chosen.title} first instead of the {owner.title}.")


def active(store: Store, settings: Settings) -> Applied:
    if not enabled(settings):
        return Applied()
    return Applied([rule for rule in listed(store) if rule.state == ACTIVE])


# ── what a run learned ───────────────────────────────────────────────────────

def lessons(store: Store, run: dict[str, Any]) -> dict[str, Any]:
    """One finished run in counts and closed words: the companies skipped as known, the rules it ran under and what each
    turned away, the criteria that turned away most, and where the delivered companies came from."""
    result = run.get("result") or {}
    rejected = result.get("rejected") or []
    criteria = [(str(c.get("id")), str(c.get("text") or "").casefold())
                for c in (run.get("goal") or {}).get("criteria") or []]
    applied: set[int] = set()
    for event in store.events_after(run["id"], 0):
        if event["kind"] == "rules":
            applied.update(event["data"].get("applied") or [])
    ruled = [str(r.get("reason") or "").casefold() for r in rejected if r.get("stage") == RULE_STAGE]
    rules = [{"id": rule.id, "kind": rule.kind, "sentence": rule.sentence,
              "skipped": (sum(reason.startswith(f"{NOT_FOR_TEXT}{rule.phrase} —".casefold()) for reason in ruled)
                          if rule.kind == "disqualifier" else 0)}
             for rule in listed(store) if rule.id in applied]
    failed: Counter[str] = Counter()
    for item in rejected:
        if item.get("reason_code") == "failed_hard_criterion" and item.get("stage") != RULE_STAGE:
            said = str(item.get("reason") or "").casefold()
            hit = max((c for c in criteria if c[1] and said.startswith(c[1])), key=lambda c: len(c[1]), default=None)
            if hit:
                failed[hit[0]] += 1
    delivered: Counter[str] = Counter(
        str((lead.get("company") or {}).get("origin") or "") for lead in result.get("leads") or []
        if lead.get("status") != "undecidable")
    well: Counter[str] = Counter(str(event.facts.get("origin") or "") for event in marks.current(store, run["id"])
                                 if event.mark in POSITIVE["company_fit"])
    return {"known_skipped": sum(1 for r in rejected if r.get("stage") == "memory"),
            "rule_skipped": len(ruled), "rules": rules,
            "criteria": [{"id": key, "rejected": count} for key, count in failed.most_common(3)],
            "sources": [{"origin": origin, "delivered": count, "went_well": well[origin]}
                        for origin, count in sorted(delivered.items(), key=lambda kv: (-kv[1], kv[0])) if origin]}


# ── erasure ──────────────────────────────────────────────────────────────────

def erase(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """``rules``'s erasure hook (``tables``). A rule that would name the erased person, or whose company IS that person
    (their own domain, named after them: a sole trader), goes; a preview loses such a company from its list. A goal a
    rule wrote into (a competitor's name, among its competitors) loses the name too: the pass over the stored runs does
    not rewrite goals."""

    def theirs(domain: str) -> bool:
        return registrable_domain(domain) in domains and memory.spells_name(domain, scrub)

    changed = 0
    for row in db.execute("SELECT id, value_json, preview_json FROM rules").fetchall():
        try:
            value, preview = json.loads(row["value_json"]), json.loads(row["preview_json"])
        except ValueError:                      # nothing can read it: it does not stay
            value, preview = None, {}
        # named on word edges only (``scrub.named``): the same letters inside other words must not switch a rule off
        if value is None or scrub.named(value) != value or theirs(str(value.get("domain") or "")):
            db.execute("DELETE FROM rules WHERE id=?", (row["id"],))
            changed += 1
            continue
        kept = [g for g in preview.get("marked_good") or [] if not theirs(str(g.get("company") or ""))]
        cleaned = scrub.named({**preview, "marked_good": kept})
        if cleaned != preview:
            db.execute("UPDATE rules SET preview_json=? WHERE id=?",
                       (json.dumps(cleaned, ensure_ascii=False, sort_keys=True), row["id"]))
            changed += 1
    for row in db.execute("SELECT id, goal_json FROM runs WHERE instr(goal_json, ?) > 0", (_NOTE,)).fetchall():
        try:
            goal = json.loads(row["goal_json"])
        except ValueError:
            continue
        cleaned = scrub.named(goal)
        if cleaned != goal:
            db.execute("UPDATE runs SET goal_json=? WHERE id=?", (json.dumps(cleaned), row["id"]))
            changed += 1
    return changed
