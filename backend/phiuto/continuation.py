"""Continue a run that stopped early, without paying again for what it had already learned.

A continuation is a NEW run with its own id, ceilings, clock and record. It starts from the stopped run's approved
Product Model, playbook and plan; it carries what that run delivered and turned away, marked ``carried``; and it reads
the companies that run had found but not judged. Those are kept in ``run_candidates`` (declared in ``tables.py``) as
discovery returns them, so that a run cut short between finding and reading loses none. The stopped run is not changed,
but for a pointer to its continuation. A public scout keeps no candidates and is never continued.
"""

from __future__ import annotations

import functools
import json
import logging
import math
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from . import documents, marks, memory, rules
from .config import Settings
from .deliver import (
    OUTSIDE_SIZE_BAND, TIMING_NOT_CHECKED, compute_confidence, explain, raise_confidence, recommend_route,
)
from .gleif import GroupEntry
from .models import Company, GoalSpec, Lead, Plan, ProductModel, Rejected, RunOptions, Study, now_iso, short_id
from .redact import without_personnummer
from .rules import RULE_STAGE
from .seed import Exclusions, companies_from_target_list
from .sourceyield import count_candidates
from .store import TERMINAL, Store
from .tables import Scrub
from .urls import registrable_domain

log = logging.getLogger("phiuto.continuation")

# a company put down at one of these stages was left unread by something that passes
_UNFINISHED_STAGES = frozenset({"clock", "budget", "fatal", "internal_error", "fetch_failed",
                                "seed"})     # "seed": a named target whose search gave no answer
_EARLY_ENDS = frozenset({"wall_clock_ceiling", "budget_ceiling", "cancelled", "error"})
_APPROVED_STAGES = frozenset({"find", "deliver", "done"})    # the stages a run reaches only past both review pauses
# the site asks not to be read by AI systems, or an earlier run of a standing scout turned it away: neither passes
_NEVER_AGAIN = frozenset({"ai_preference", "standing"})
# A continuation copies what was collected into a newer run, whose retention counts from its own start. So it is for a
# run that stopped recently, counted from the FIRST run of a chain: carrying cannot keep a person's data alive for good
CONTINUE_WITHIN_DAYS = 30


class NotContinuable(Exception):
    """Why a run is not continued, in a sentence its owner can act on."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _unread(rejected: dict[str, Any]) -> bool:
    """A stored rejection that a continuation does not take over: it reads that company again. A rule turns a company
    away only while it is switched on, so what one turned away is put to the rules as they are now."""
    if rejected.get("stage") == RULE_STAGE:
        return True
    return rejected.get("reason_code") == "not_attempted" and rejected.get("stage") not in _NEVER_AGAIN


def _read_again(store: Store) -> Callable[[dict[str, Any]], bool]:
    """:func:`_unread`, and also a company the stopped run passed over as known which is no longer skipped: the seller
    has restored it since, or its snooze has run out, and a new run would read it."""
    skipped = {row["company_key"] for row in memory.companies(store) if row["skipped"]}

    def again(rejected: dict[str, Any]) -> bool:
        if _unread(rejected):
            return True
        if rejected.get("stage") != "memory":
            return False
        key = memory.company_key(str(rejected.get("domain") or ""))
        # an erasure takes a company out of the memory too: that is not a restore
        return bool(key) and key not in skipped and not memory.is_erased_company(
            store, key, str(rejected.get("company_name") or ""))

    return again


def _number(value: Any, otherwise: float) -> float:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return float(value) if ok else otherwise


# ── the companies a run found ────────────────────────────────────────────────


def _packed(company: Company) -> dict[str, Any]:
    # the discovery prior is not part of the model's dump, and without it the queue would be read in another order
    return without_personnummer({**company.model_dump(), "prior": company._prior})


def _unpacked(text: str) -> Company:
    held = json.loads(text)
    prior = _number(held.pop("prior", None), 0.5)
    company = Company.model_validate(held)
    company._prior = prior
    return company


def _keep(store: Store, run_id: str, companies: Iterable[Company]) -> None:
    ts = now_iso()
    with store.tx() as db:
        for company in companies:
            # discovery holds its companies across waits: an erasure made meanwhile has already been through the rows,
            # and a business that trades under the erased person's name must not be written back after it
            if memory.is_erased_find(store, company.name, company.domain):
                continue
            # a company that only names the erased person (a search's own words, "… appointed VD") is noted without them
            held = store.without_erased(run_id, company.domain, _packed(company))
            # ``status`` is unused; the column stays, as dropping it would need a migration
            store.write("INSERT OR IGNORE INTO run_candidates(run_id,domain,company_json,status,ts) "
                        "VALUES(?,?,?,'found',?)", (run_id, company.domain, json.dumps(held, ensure_ascii=False), ts))
        # a name erased while the run was going, out of this run's rows: the erasure itself went through the others
        store.erase_since(db, run_id, functools.partial(erase, run_id=run_id))


def found(store: Store, settings: Settings, run_id: str, companies: list[Company]) -> None:
    """What discovery has just returned. Never fails a run: without the note a continuation only finds less."""
    if settings.visitor or not companies:
        return
    try:
        _keep(store, run_id, companies)
    except sqlite3.Error as exc:
        log.error("the companies found were not noted: %s", type(exc).__name__)


def dropped(store: Store, run_id: str, domains: Iterable[str]) -> None:
    """Companies the seller's edit at the plan pause took out of the run: a continuation must not bring them back."""
    try:
        with store.tx():
            for domain in domains:
                store.write("DELETE FROM run_candidates WHERE run_id=? AND domain=?", (run_id, domain))
    except sqlite3.Error as exc:
        log.error("the companies taken out were not noted: %s", type(exc).__name__)


def unfinished(store: Store, run: dict[str, Any]) -> list[Company]:
    """The companies ``run`` found and never judged, in the order it found them. The result says what was judged (it is
    written as the run goes); the table says what was found. A company the run lists as not attempted but never
    returned from discovery (the clock cut the search) is read from that entry."""
    result = run.get("result") or {}
    rejected = result.get("rejected") or []
    again = _read_again(store)
    judged = {lead["company"]["domain"] for lead in result.get("leads") or []}
    judged |= {r.get("domain") for r in rejected if not again(r)}
    out: dict[str, Company] = {}
    for row in store.rows("SELECT domain,company_json FROM run_candidates WHERE run_id=? ORDER BY rowid", (run["id"],)):
        if row["domain"] not in judged:
            out[row["domain"]] = _unpacked(row["company_json"])
    for entry in rejected:
        domain = entry.get("domain")
        if domain and again(entry) and domain not in judged and domain not in out:
            out[domain] = Company(id=short_id(domain), name=entry.get("company_name") or domain, domain=domain,
                                  website=f"https://{domain}/")
    return list(out.values())


# ── whether a run can be continued, and with what ────────────────────────────


def stopped_early(run: dict[str, Any]) -> bool:
    """Whether an ended run left work undone for a reason that need not happen again."""
    if run.get("status") in ("cancelled", "failed", "interrupted"):
        return True
    if run.get("status") != "done":
        return False
    result = run.get("result") or {}
    report = result.get("gap_report") or {}
    if report.get("termination") in _EARLY_ENDS or report.get("source_failures"):
        return True
    return any(r.get("reason_code") == "not_attempted" and r.get("stage") in _UNFINISHED_STAGES
               for r in result.get("rejected") or [])


def _counted(result: dict[str, Any]) -> int:
    """What the goal counts in a stored result: the engine's rule (``_FindState.counted``)."""
    people = result.get("people", True)
    return sum(1 for lead in result.get("leads") or []
               if (lead.get("person") if people else lead.get("status") == "company_only"))


def _sites_read(result: dict[str, Any]) -> int:
    """How many companies' own sites a stored result had read, less those the continuing run will read, and count,
    again: what its funnel counted or, for one that stopped before it wrote a funnel, what its last live result did."""
    funnel = (result.get("gap_report") or {}).get("funnel") or []
    count = next((step.get("count") for step in funnel if step.get("label") == "Usable website"), result.get("sites_read"))
    again = sum(1 for r in result.get("rejected") or [] if _unread(r) and r.get("criteria"))
    return max(0, int(_number(count, 0.0)) - again)


def _first_started(run: dict[str, Any]) -> str:
    return str((run.get("extras") or {}).get("first_started") or run.get("created_at") or "")


def _too_old(run: dict[str, Any], now: datetime) -> bool:
    try:
        started = datetime.fromisoformat(_first_started(run))
    except ValueError:
        return True      # an age nobody can tell is not a young one
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return now - started > timedelta(days=CONTINUE_WITHIN_DAYS)


def check(store: Store, run: dict[str, Any] | None, *, now: datetime | None = None) -> None:
    """:class:`NotContinuable` unless ``run`` may be continued."""
    if run is None:
        raise NotContinuable("There is no such run.")
    if run.get("status") not in TERMINAL:
        raise NotContinuable("This run has not ended. Cancel it first to continue it in a new run.")
    extras = run.get("extras") or {}
    approved = run.get("stage") in _APPROVED_STAGES or extras.get("continues")
    if not (approved and run.get("model") and run.get("goal") and run.get("plan")):
        raise NotContinuable("This run stopped before its plan was approved, so there is nothing to continue. "
                             "Start it again.")
    later = extras.get("continued_by")
    if later and store.get_run(str(later)):
        raise NotContinuable(f"This run was already continued, as run {later}. Continue that one.")
    if not stopped_early(run):
        raise NotContinuable("This run was not cut short, so there is nothing to continue.")
    if _too_old(run, now or datetime.now(timezone.utc)):
        raise NotContinuable(f"This run started more than {CONTINUE_WITHIN_DAYS} days ago. Start a new search instead.")
    wanted = _number(run["goal"].get("n_leads"), 0.0)
    if run.get("status") == "done" and wanted and _counted(run.get("result") or {}) >= wanted:
        raise NotContinuable("This run found the companies it was asked for.")


def ended(store: Store, settings: Settings, run_id: str, seconds: float, cost_eur: float) -> None:
    """The clock and the meter of a run that is ending without having finished, kept beside it: a run cancelled or
    failed before any result was written holds neither, and one stopped after a snapshot holds them as they were then.
    Never fails a run."""
    if settings.visitor:
        return
    try:
        row = store.row("SELECT status FROM runs WHERE id=?", (run_id,))
        if row is not None and row["status"] != "done":         # a finished run's result holds both
            store.set_run_extras(run_id, {**store.run_extras(run_id), "ended_after_s": round(seconds, 1),
                                          "ended_cost_eur": cost_eur})
    except Exception as exc:        # noqa: BLE001 — called while the run is being closed, which must go on
        log.error("what a stopped run had used was not noted: %s", type(exc).__name__)


def remainder(run: dict[str, Any], settings: Settings, ledger_eur: float | None) -> tuple[float, float]:
    """``(euros, minutes)`` the stopped run is known to have left of its own ceilings. ``ledger_eur``: what the
    workspace's spend ledger counts it at, which knows the calls made after the last snapshot; the largest figure is
    the one believed. A run that was killed recorded no end: how long it ran is not known, nor, without a row in the
    ledger, what it spent, and nothing of what is not known is left to offer."""
    options, result, extras = run.get("options") or {}, run.get("result") or {}, run.get("extras") or {}
    # only a result written at the run's end, or the note an early end leaves (:func:`ended`), says what it used
    recorded = run.get("status") == "done" or bool(result.get("gap_report")) or "ended_after_s" in extras
    spent = max(_number(result.get("total_cost_eur"), 0.0), _number(extras.get("ended_cost_eur"), 0.0),
                _number(ledger_eur, 0.0))
    ran = max(_number(result.get("elapsed_seconds"), 0.0), _number(extras.get("ended_after_s"), 0.0))
    money = _number(options.get("budget_eur"), settings.budget_eur) - spent
    minutes = _number(options.get("max_minutes"), settings.max_minutes) - ran / 60
    money, minutes = (money if recorded or ledger_eur is not None else 0.0), (minutes if recorded else 0.0)
    # rounded down, so the default is never a cent or a second more than what was left
    return max(0.0, math.floor(round(money, 6) * 100) / 100), max(0.0, math.floor(round(minutes, 6) * 10) / 10)


def options_for(run: dict[str, Any], settings: Settings, *, ledger_eur: float | None, budget_eur: float | None,
                max_minutes: float | None, review: bool, excluded: Sequence[str] = ()) -> RunOptions:
    """The stopped run's options with the ceilings the seller approves now — by default what it is known to have left
    unspent — and with ``excluded``, what they exclude today. The thorough search is not run again: the stopped run
    either ran it or was stopped before it, and it is the dearest."""
    money, minutes = remainder(run, settings, ledger_eur)
    budget = money if budget_eur is None else budget_eur
    clock = minutes if max_minutes is None else max_minutes
    if not budget > 0:
        raise NotContinuable("The stopped run used its whole budget, or what it spent is not known. State budget_eur, "
                             "the new ceiling, to continue it.")
    if not clock > 0:
        raise NotContinuable("The stopped run used all its time, or how long it ran is not known. State max_minutes, "
                             "the new ceiling, to continue it.")
    old = RunOptions.model_validate(run.get("options") or {})
    # today's first: the start of a run caps the list
    exclusions = list(dict.fromkeys(entry for entry in (*excluded, *old.exclusions) if entry.strip()))
    return old.model_copy(update={"budget_eur": budget, "max_minutes": clock, "review": review, "thorough": False,
                                  "exclusions": exclusions})


# ── what the seller has chosen since the run stopped ─────────────────────────


def lists_now(store: Store) -> tuple[list[str], list[str], list[str]]:
    """``(do-not-contact entries, customers, document ids)`` of the exclusions and customers lists the workspace holds
    today. They only narrow a search, so a continuation reads them as a new run does, not as the stopped run did."""
    held: dict[str, list[str]] = {"exclusions": [], "customers": []}
    read: list[str] = []
    for doc in store.list_documents():
        if doc["status"] == "ready" and doc["kind"] in held:
            text = (store.get_document(doc["id"], with_text=True) or {}).get("text") or ""
            held[doc["kind"]] += documents.stored_companies(text)
            read.append(doc["id"])
    return held["exclusions"], held["customers"], read


def _set_aside(store: Store, settings: Settings, options: RunOptions, domains: Iterable[str]) -> dict[str, Rejected]:
    """Of the delivered companies at ``domains``, those the seller has marked or snoozed since: a continuation does not
    deliver them again, but lists them as the known companies they are. One that memory holds only as delivered is what
    the stopped run itself wrote."""
    known = memory.known_companies(store, settings, options, "")
    met = {domain for domain in domains if domain in known}      # asking is what records them (``KnownDomains``)
    return {r.domain: r.model_copy(update={"carried": True}) for r in known.skipped()
            if r.domain in met and r.reason_code != "already_delivered"}


def _left_out(store: Store, settings: Settings, options: RunOptions, leads: list[Lead], excl: Exclusions,
              ruled: rules.Applied) -> dict[str, Rejected]:
    """Of the carried ``leads``, those a new run would not deliver today, by domain, as entries of the rejected set:
    marked or snoozed, on an exclusion or customers list, or turned away by a rule that is on."""
    out = _set_aside(store, settings, options, [lead.company.domain for lead in leads])
    for lead in leads:
        company = lead.company
        if company.domain in out:
            continue
        reason = excl.hit(company.name, company.domain, orgnr=company.orgnr)
        if reason:
            out[company.domain] = Rejected(company_name=company.name, domain=company.domain, carried=True,
                                           reason_code="excluded_by_seller", stage="plan", reason=reason)
        elif turned := ruled.check(company):    # its criteria: a later continuation reads it again, and counts it once
            out[company.domain] = turned.model_copy(update={"carried": True, "criteria": lead.criteria})
    return out


def _contact_now(lead: Lead, settings: Settings, ruled: rules.Applied) -> Lead:
    """``lead`` with the contact today's job-title rules choose among the people its pages named, as a new run chooses
    one. Another contact takes dials, reasons and a route of their own, and no draft written to the first."""
    owner, group, said = ruled.prefer_owner(lead.person, lead.buying_group)
    if not said:
        return lead
    if owner is None or owner is lead.person:       # nobody else suited: the contact stays, and the lead says why
        lead.why_not = list(dict.fromkeys([*lead.why_not, said]))
        return lead
    lead.person, lead.buying_group, lead.approach = owner, group, None
    lead.status = "qualifying" if owner.contact_route else "unreachable"
    lead.confidence = compute_confidence(lead, owner.corroborated, False)
    explain(lead, [said])
    lead.raise_confidence = raise_confidence(lead)
    # neither their size nor what was looked for about their news changed with the contact
    lead.gaps = ([g for g in lead.gaps if g in (OUTSIDE_SIZE_BAND, TIMING_NOT_CHECKED)]
                 + (["contact_route_not_published"] if lead.status == "unreachable" else []))
    lead.routing = recommend_route(lead, settings)
    return lead


def offer(store: Store, run: dict[str, Any], settings: Settings, ledger_eur: float | None,
          saved_exclusions: Sequence[str] = ()) -> dict[str, Any] | None:
    """What the UI shows beside an ended run: what a continuation would carry and the ceilings it would get by default;
    ``{"continued_by": id}`` for a run already continued; ``None`` when there is nothing to offer."""
    if settings.visitor:
        return None
    later = (run.get("extras") or {}).get("continued_by")
    if later and store.get_run(str(later)):
        return {"continued_by": later}
    try:
        check(store, run)
    except NotContinuable:
        return None
    result = run.get("result") or {}
    money, minutes = remainder(run, settings, ledger_eur)
    delivered = [Lead.model_validate(lead) for lead in result.get("leads") or []]
    do_not_contact, customers, _read = lists_now(store)
    excl = Exclusions(GoalSpec.model_construct(
        exclusions=[*(run["goal"].get("exclusions") or []), *saved_exclusions, *do_not_contact, *customers]))
    aside = _left_out(store, settings, RunOptions.model_validate(run.get("options") or {}), delivered, excl,
                      rules.active(store, settings, run["website"]))
    again = _read_again(store)
    return {"budget_eur": money, "max_minutes": minutes, "leads": len(delivered) - len(aside),
            "rejected": sum(1 for r in result.get("rejected") or [] if not again(r)) + len(aside),
            "candidates": sum(1 for c in unfinished(store, run) if not excl.hit(c.name, c.domain, orgnr=c.orgnr))}


def carry(store: Store, old_id: str, new_id: str, customers: Sequence[str] = ()) -> None:
    """Write into the new run everything it starts from, before its first step, so that the new run stands on its own:
    it can be continued in turn, and it does not depend on the old one staying. And the old run's pointer. One
    transaction: a process that dies on the way leaves neither.
    ``customers``: those of the customers lists held today, which the model carried over may not have read."""
    with store.tx():
        _carry(store, old_id, new_id, customers)


def _names_left(targets: list[str], found: Iterable[Company], rejected: list[dict[str, Any]]) -> list[str]:
    """The targets the seller wrote by name that the stopped run does not answer for: it found no company by that name and
    does not list it. Read off what is kept and not off its plan, which says "looked up" before the rows are written that
    say what came of it: a run that stopped in between would lose them."""
    answered = {company.name for company in found} | {entry.get("company_name") for entry in rejected}
    _addresses, names = companies_from_target_list(GoalSpec(statement="", target_list=targets), set())
    return [name for name in names if name not in answered]


def _carry(store: Store, old_id: str, new_id: str, customers: Sequence[str]) -> None:
    old = store.get_run(old_id)
    if old is None:
        raise NotContinuable("There is no such run.")
    result = old.get("result") or {}
    leads = [{**lead, "id": short_id(new_id, lead["company"]["domain"]), "carried": True, "cost_eur": 0.0}
             for lead in result.get("leads") or []]
    again = _read_again(store)
    rejected = [{**r, "carried": True} for r in result.get("rejected") or [] if not again(r)]
    kept = {key: result[key] for key in ("people", "studies", "market") if key in result}
    kept["sites_read"] = _sites_read(result)
    model = old["model"]
    if customers:   # the seller's site is not read again, so what a new run would fold into the model is folded in here
        model = {**model, "named_customers": list(dict.fromkeys([*(model.get("named_customers") or []), *customers]))}
    # every company the stopped run found is kept, judged or not — a rejection does not say which source its company came
    # from, the found record does — and then the unread ones that run only listed
    rows = store.rows("SELECT company_json FROM run_candidates WHERE run_id=? ORDER BY rowid", (old_id,))
    held = [*(_unpacked(row["company_json"]) for row in rows), *unfinished(store, old)]
    plan = old["plan"] and {
        **old["plan"], "targets_left": _names_left((old["goal"] or {}).get("target_list") or [], held, rejected)}
    store.update_run(new_id, model_json=model, goal_json=old["goal"], plan_json=plan,
                     strategy_json=old.get("strategy"), result_json={"leads": leads, "rejected": rejected, **kept})
    _keep(store, new_id, held)
    # the open registers' count, which a continuation asks for again only if it searches: kept beside the run, where no
    # snapshot writes over it, for a continuation that is itself stopped before it wrote anything
    estimate = (result.get("gap_report") or {}).get("market_estimate")
    register = ({"register_count": estimate["register_count"], "countries": estimate["countries"],
                 "geographies": (old.get("goal") or {}).get("geographies")}
                if estimate else store.run_extras(old_id).get("register"))
    store.set_run_extras(new_id, {**store.run_extras(new_id), "first_started": _first_started(old),
                                  **({"register": register} if register else {})})
    store.set_run_extras(old_id, {**store.run_extras(old_id), "continued_by": new_id})


def earlier_marks(store: Store, run: dict[str, Any]) -> dict[str, str]:
    """``{lead id: mark}``: what the seller marked, in a run this one continues, the companies it carried from there. A
    mark stays with the run it was made in (copying it would count it twice), so it is read from there; the newest run's
    wins."""
    carried = {memory.company_key(str(lead["company"].get("domain") or "")): lead["id"]
               for lead in (run.get("result") or {}).get("leads") or [] if lead.get("carried")}
    carried.pop("", None)
    out: dict[str, str] = {}
    seen: set[str] = set()
    before = str((run.get("extras") or {}).get("continues") or "")
    while carried and before and before not in seen:
        seen.add(before)
        found = {carried[e.company_key]: e.mark for e in marks.current(store, before) if e.company_key in carried}
        out = {**found, **out}
        before = str(store.run_extras(before).get("continues") or "")
    return out


# ── inside the run that continues ────────────────────────────────────────────


@dataclass(frozen=True)
class _CarriedGroup:
    """A carried lead's corporate group, read back from the fact the lead keeps: what the roll-up at delivery needs to
    join it with a sister company read now (``extras.group_rollup``)."""

    company_id: str
    key: str
    lei: str
    verified: bool

    def entry(self, name: str) -> GroupEntry:
        return GroupEntry(self.company_id, name, self.key, self.lei, verified=self.verified)


def _carried_group(lead: Lead) -> _CarriedGroup | None:
    fact = lead.extra_facts.get("group")
    if not isinstance(fact, dict):
        return None
    key = str(fact.get("group_key") or f"company:{lead.company.id}")
    return _CarriedGroup(lead.company.id, key, str(fact.get("lei") or ""), fact.get("number_source") != "site")


@dataclass
class Resume:
    """What a continuing run starts from, read back from its own row (:func:`carry`)."""

    continues: str
    model: ProductModel
    plan: Plan
    leads: list[Lead] = field(default_factory=list)
    rejected: list[Rejected] = field(default_factory=list)
    candidates: list[Company] = field(default_factory=list)
    studies: dict[str, Study] = field(default_factory=dict)
    market: dict[str, Any] = field(default_factory=dict)
    sites_read: int = 0         # companies whose own site the stopped runs read, for the funnel
    register: dict[str, Any] = field(default_factory=dict)      # what the open registers counted for the stopped run
    prepared: bool = False      # whether the free sources have been asked about yet: only a further search needs it

    def take_up(self, known: set[str]) -> list[Company]:
        """Mark what the stopped run judged as known, so it is never looked up again — and so that a company it
        delivered is not turned away here as "already delivered" — and answer the companies still to read. One of
        those the workspace has remembered since is turned away as in any run."""
        for domain in [lead.company.domain for lead in self.leads] + [r.domain for r in self.rejected]:
            if domain:
                known.add(domain)
        pool = [company for company in self.candidates if company.domain not in known]
        known.update(company.domain for company in pool)
        return pool

    def as_chosen_now(self, store: Store, settings: Settings, options: RunOptions, goal: GoalSpec,
                      ruled: rules.Applied, pool: list[Company], rejected: list[Rejected]) -> list[Company]:
        """What the seller has chosen since the run stopped, applied to what this one takes over as a new run would
        apply it: a carried lead they have since marked, snoozed, excluded or ruled out is listed instead of delivered,
        a contact a rule names gives way, and an excluded candidate is listed in ``rejected`` and never read."""
        excl = Exclusions(goal)
        left = _left_out(store, settings, options, self.leads, excl, ruled)
        self.leads = [_contact_now(lead, settings, ruled) for lead in self.leads if lead.company.domain not in left]
        self.rejected += left.values()
        kept = []
        for company in pool:
            reason = excl.hit(company.name, company.domain, orgnr=company.orgnr)
            if reason:
                rejected.append(Rejected(company_name=company.name, domain=company.domain,
                                         reason_code="excluded_by_seller", stage="plan", reason=reason))
            else:
                kept.append(company)
        return kept

    def reread(self, store: Store, run_id: str, pool: list[Company], settings: Settings, options: RunOptions,
               goal: GoalSpec, ruled: rules.Applied, rejected: list[Rejected]) -> list[Company]:
        """What is carried, read again once the plan pause and the probe are over: an erasure made meanwhile went
        through the stored rows, so the copy read before those waits must not be what is written, and what the seller
        has chosen by now applies (:meth:`as_chosen_now`). Answers ``pool`` with each carried company as it is stored
        now, and without those no longer there."""
        now = load(store, run_id)
        assert now is not None
        self.leads, self.rejected, self.studies, self.market = now.leads, now.rejected, now.studies, now.market
        carried = {company.domain for company in self.candidates}
        stored = {company.domain: company for company in now.candidates}
        pool = [stored[c.domain] if c.domain in carried else c
                for c in pool if c.domain not in carried or c.domain in stored]
        return self.as_chosen_now(store, settings, options, goal, ruled, pool, rejected)

    def counted(self, people: bool) -> int:
        """How many of the carried leads count towards the goal."""
        return sum(1 for lead in self.leads
                   if (lead.person is not None if people else lead.status == "company_only"))

    def seed(self, state: Any) -> None:
        """Put the carried leads and rejections into the engine's find state: they count towards the goal, they are in
        every snapshot, and a company reached on a second domain is recognised."""
        state.leads.extend(self.leads)
        state.rejected.extend(self.rejected)
        state.named = sum(1 for lead in self.leads if lead.person)
        state.fit_count = sum(1 for lead in self.leads if lead.status != "undecidable")
        state.fetched_ok = max(self.sites_read, len(self.leads))        # a lead's site was read
        # by source: what was delivered, and what is turned away, by an earlier run or by what the seller excludes now
        turned = {entry.domain for entry in state.rejected} - {lead.company.domain for lead in self.leads}
        count_candidates(state.source_candidates, [lead.company for lead in self.leads]
                         + [company for company in self.candidates if company.domain in turned])
        # the market card is carried; its one sentence about the stopped run's own counts is not
        state.market = {key: value for key, value in self.market.items() if key != "market_scout"}
        # the company-page study is built again from the leads the result holds: the carried pages, their titles and
        # the lookups that found them belong to it
        study = self.studies.get("linkedin")
        titles = {item.url: item.title for item in study.top} if study else {}
        state.linkedin_asked = study.n_queries if study else 0
        for lead in self.leads:
            state.claim(lead.company)
            for page in lead.company.profiles:
                if page.url in titles:
                    state.linkedin_titles[lead.company.domain] = titles[page.url]
            group = _carried_group(lead)
            if group:
                state.groups[lead.company.id] = group

    def counted_before(self, countries: list[str], geographies: list[str], narrowed: bool) -> dict[str, Any]:
        """What the open registers counted for the stopped run, as ``matrix.market_estimate`` takes it; empty when they
        counted nothing, or the market has been changed since."""
        count = self.register.get("register_count")
        if not count or self.register.get("geographies") != geographies:
            return {}
        covered = self.register.get("countries") or []
        return {"register_count": count, "countries": covered, "uncovered": [c for c in countries if c not in covered],
                "narrowed": narrowed and "SE" in covered}


def load(store: Store, run_id: str) -> Resume | None:
    """``None`` for a run that continues none."""
    extras = store.run_extras(run_id)
    old = extras.get("continues")
    if not old:
        return None
    run = store.get_run(run_id) or {}
    result = run.get("result") or {}
    rows = store.rows("SELECT company_json FROM run_candidates WHERE run_id=? ORDER BY rowid", (run_id,))
    return Resume(continues=str(old), model=ProductModel.model_validate(run.get("model")),
                  plan=Plan.model_validate(run.get("plan")),
                  leads=[Lead.model_validate(lead) for lead in result.get("leads") or []],
                  rejected=[Rejected.model_validate(r) for r in result.get("rejected") or []],
                  candidates=[_unpacked(row["company_json"]) for row in rows],
                  studies={name: Study.model_validate(s) for name, s in (result.get("studies") or {}).items()},
                  market=result.get("market") or {}, sites_read=int(_number(result.get("sites_read"), 0.0)),
                  register=extras.get("register") or {})


def to_remember(store: Store, leads: list[Lead]) -> list[Lead]:
    """The leads company memory is to be told about: a carried one only when the stopped run never wrote it (it ended
    before delivering), so no company is written twice."""
    if not any(lead.carried for lead in leads):
        return leads
    held = {row["company_key"] for row in memory.companies(store)}
    # nor one that trades under an erased person's name: memory has just forgotten it, and this copy is older than that
    return [lead for lead in leads
            if not (lead.carried and (memory.company_key(lead.company.domain) in held
                                      or store.is_erased(lead.company.name, lead.company.domain)))]


def erase(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str], run_id: str = "") -> int:
    """``run_candidates``' erasure hook (``tables``), for every run or for ``run_id`` alone. A record loses the erased
    person's name; a company that IS that person (it is named after them, or its domain is) is dropped whole."""
    changed = 0
    holds, args = scrub.where("domain", "company_json")
    of_run, args = (" AND run_id=?", (*args, run_id)) if run_id else ("", args)
    for row in db.execute(f"SELECT run_id,domain,company_json FROM run_candidates WHERE {holds}{of_run}", args).fetchall():
        held = json.loads(row["company_json"])
        cleaned = scrub(held)
        key = (row["run_id"], row["domain"])
        theirs = scrub.is_company(str(held.get("name") or "")) or memory.spells_name(row["domain"], scrub)
        if registrable_domain(row["domain"]) in domains and theirs:
            db.execute("DELETE FROM run_candidates WHERE run_id=? AND domain=?", key)
        elif cleaned != held:
            db.execute("UPDATE run_candidates SET company_json=? WHERE run_id=? AND domain=?",
                       (json.dumps(cleaned, ensure_ascii=False), *key))
        else:
            continue
        changed += 1
    return changed
