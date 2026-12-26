"""Standing scouts: an approved search that runs again on a schedule, under a ceiling (docs/adr/0025).

The seller approves a search once — a finished run, how often, what one run may spend and how long it may take, and what
all its runs of a month may spend together — and from then on it runs unattended. Each run delivers only companies the
workspace does not already know. Nothing is ever sent to anyone.

What makes it safe to leave alone:

* the whole budget of a run is reserved against the month BEFORE the run starts, for the scout and for all scouts
  together (``Settings.unattended_month_eur``); a slot that cannot be reserved is skipped and recorded;
* a slot is claimed by one conditional UPDATE under a lease and written once (``watch_runs`` is keyed by scout and
  slot), so two tickers cannot start it twice, and a ticker that died is cleared when its lease ends;
* what nobody can account for counts as spent: an interrupted run, or a slot whose run was never recorded, keeps its
  whole reservation;
* it runs only with the approved Product Model and playbook it was approved with, and three failures in a row pause it;
* it repeats the approved run's options; only what narrows a search (saved exclusions, exclusion and customers lists) is
  taken as it stands at each run.

Local mode only: whose key would pay for an unattended hosted run is not decided (docs/adr/0025).
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import ValidationError

from . import documents, memory
from .config import Settings
from .hosting import Hosting
from .models import ProductModel, Rejected, RunOptions
from .policy import recruiting_refusal
from .rules import RULE_STAGE
from .store import TERMINAL, Store
from .strategy import load_strategy
from .tables import Scrub
from .urls import isolated_site, registrable_domain, seller_key

log = logging.getLogger("phiuto.watch")

CADENCES = (1, 7, 14, 30)           # days between two runs
MAX_FAILURES = 3                    # in a row, and the scout pauses
MIN_BUDGET_EUR = 0.5
TURNED_AWAY_DAYS = 90               # a company an earlier run turned away on its merits is not paid for again for this long
_START_LEASE_S = 120                # from a claim to its run being recorded: one synchronous call
_RUN_GRACE_S = 900                  # how far past its own wall clock a run is still believed alive without a claim
_CLAIM = "claim:"                   # what ``running_run_id`` and ``watch_runs.run_id`` hold between the two
_MAX_LIST = 500                     # as the start route caps a list after its documents are merged in (api/runs.py)
_LISTS = {"targets": "target_list", "exclusions": "exclusions"}
_NARROWING = ("exclusions", "customers")    # the kinds of list that can only take companies away from a search
_NO_PLAYBOOK = "off"                # ``watches.strategy_id`` of a search that was approved without a playbook
_SUPERSEDED = "superseded_for"      # in a run's extras: the scout that has since approved other versions than it used
_COMPANY_LISTS = frozenset({"target_list", "exclusions", "competitors"})          # options that name companies
_ON_MERIT = frozenset({"failed_hard_criterion", "unresolvable_entity"})
_OWN = ("review", "thorough", "include_seen", "budget_eur", "max_minutes")        # the scout sets these itself
_TURNED_AWAY = ("An earlier run of this standing scout assessed this company and did not keep it; it is not paid for "
                f"again for {TURNED_AWAY_DAYS} days.")
_FOUND_BEFORE = ("An earlier run of this standing scout found this company and stopped before it delivered; it is "
                 "among that run's leads.")
_CUT_SHORT = frozenset({"budget_ceiling", "wall_clock_ceiling"})        # endings of a run its own ceiling stopped
_FINDS_LISTED = 10                  # how many of a scout's runs that found someone its entry links
_OTHER_VERSIONS = " It will search with the Product Model and playbook you approved last for this site"

REASONS = {
    "by_you": "Paused by you.",
    "failures": f"Paused: {MAX_FAILURES} runs in a row failed, or reached their budget or time limit before they found "
                "anyone.",
    "spend_ceiling": "Waiting: this workspace's spending ceiling (PHIUTO_DAY_EUR or PHIUTO_MONTH_EUR) leaves no room for "
                     "one run's budget. It runs once there is room.",
    "memory_off": "Paused: company memory is switched off (PHIUTO_MEMORY), so a run could not leave out what you "
                  "already have.",
    "acceptable_use": "Paused: the brief or the job titles ask for people to hire, which Phiuto does not do.",
    "ceiling_raised": "A ceiling was raised: approve the new terms to go on.",
    "versions_changed": "The approved Product Model or playbook for this site changed or is gone: approve again to go on.",
    "unreadable": "Stopped: its saved options can no longer be read. Delete it and keep a new run scouting.",
}

# (website, options, extras) -> run id: the admission path a normal run takes (``tenancy.Runs.start``)
Start = Callable[[str, RunOptions, dict[str, Any]], str]


class WatchRefused(ValueError):
    """Why a scout was not created or changed: ``code`` for a client to branch on, the message in plain words."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Terms:
    """What the seller approves: how often, what one run may spend and take, and what a month may spend."""

    cadence_days: int
    budget_eur: float
    max_minutes: float
    month_cap_eur: float

    def sentence(self, ceiling_eur: float) -> str:
        every = "every day" if self.cadence_days == 1 else f"every {self.cadence_days} days"
        return (f"It runs again {every}, unattended. One run spends at most €{self.budget_eur:.2f} and takes at most "
                f"{self.max_minutes:g} minutes; this scout spends at most €{self.month_cap_eur:.2f} in a calendar month "
                f"(UTC), and all standing scouts together at most €{ceiling_eur:.2f}. The amounts are estimates from "
                "model usage, and the last call of a run can pass its budget slightly. It finds companies and sends "
                "nothing to anyone.")


@dataclass(frozen=True)
class Tick:
    """What one due scout came to: ``started``, ``busy``, ``month_cap``, ``workspace_cap``, ``spend_ceiling``,
    ``needs_approval``, ``paused``, ``stopped`` or ``failed``."""

    watch_id: str
    outcome: str
    run_id: str = ""


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _month(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m")


def _fold(entry: str) -> str:
    return " ".join(entry.split()).casefold()


def _json(text: str | None, default: Any) -> Any:
    try:
        value = json.loads(text) if text else default
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


def _get(store: Store, watch_id: str) -> sqlite3.Row:
    row = store.row("SELECT * FROM watches WHERE id=?", (watch_id,))
    if row is None:
        raise WatchRefused("not_found", "There is no such standing scout in this workspace.")
    return row


def _terms(row: sqlite3.Row) -> Terms:
    return Terms(row["cadence_days"], row["budget_eur"], row["max_minutes"], row["month_cap_eur"])


def _spent(db: sqlite3.Connection, month: str, watch_id: str = "") -> float:
    """What a month's unattended runs have cost, or hold reserved until their cost is known."""
    sql = "SELECT COALESCE(SUM(CASE WHEN settled=1 THEN cost_eur ELSE reserved_eur END),0) FROM watch_runs WHERE month=?"
    args: tuple[Any, ...] = (month,)
    if watch_id:
        sql, args = sql + " AND watch_id=?", (month, watch_id)
    return float(db.execute(sql, args).fetchone()[0])


# ── what a scout runs with ───────────────────────────────────────────────────


def approved_ids(store: Store, website: str) -> tuple[str, str]:
    """``(Product Model id, playbook id)`` a run of this website would start from today; "" where the seller has
    approved none that can be used (``understand._stored_model`` and ``_stored_playbook`` read the same rows)."""
    site = seller_key(website)
    model = store.latest_seller_model(status="approved", site=site)
    if model is not None:
        try:
            ProductModel.model_validate(model)
        except ValidationError:
            model = None
    playbook = store.latest_strategy(status="approved", site=site)
    loaded = load_strategy(playbook)
    return (str(model["id"]) if model else "",
            str(playbook["id"]) if playbook and loaded is not None and loaded.segments else "")


def _versions(store: Store, website: str, strategy_id: str) -> tuple[str, str]:
    """:func:`approved_ids` as a scout with this playbook id uses them: a search approved without a playbook takes none
    up, whatever the seller approves for the site later."""
    model_id, latest = approved_ids(store, website)
    return model_id, _NO_PLAYBOOK if strategy_id == _NO_PLAYBOOK else latest


def _searched_otherwise(store: Store, run: Mapping[str, Any]) -> bool:
    """Whether the versions approved for this run's website are others than the ones it searched with: a scout made from
    it takes the approved ones."""
    site = seller_key(run["website"])
    approved = store.latest_seller_model(status="approved", site=site)
    try:
        if approved is not None and ProductModel.model_validate(approved) != ProductModel.model_validate(run["model"]):
            return True
    except ValidationError:         # one that cannot be read is no version a scout would take
        pass
    used, kept = load_strategy(run.get("strategy")), load_strategy(store.latest_strategy(status="approved", site=site))
    return bool(used and used.segments and kept and kept.segments and kept.segments != used.segments)


def _documents(store: Store, ids: Any) -> list[str]:
    """Those of ``ids`` that are still documents of this workspace."""
    present = {d["id"] for d in store.list_documents() if d["status"] in {"ready", "needs_transcription"}}
    return [i for i in (ids if isinstance(ids, list) else []) if i in present]


def _run_documents(store: Store, own: Any) -> list[str]:
    """What a run of a scout reads: every exclusion and customers list the workspace holds now — they only narrow, so
    one replaced or added since the approval counts — and those of the scout's own documents that are still there. The
    narrowing lists come first: a run reads a limited number of documents."""
    narrowing = [d["id"] for d in store.list_documents() if d["status"] == "ready" and d["kind"] in _NARROWING]
    return list(dict.fromkeys([*narrowing, *_documents(store, own)]))


def _list_entries(store: Store, ids: list[str]) -> dict[str, list[str]]:
    """The companies of the target and exclusion lists among ``ids``, by the option they are merged into."""
    found: dict[str, list[str]] = {name: [] for name in _LISTS.values()}
    for doc_id in ids:
        doc = store.get_document(doc_id, with_text=True)
        if doc and doc["kind"] in _LISTS:
            found[_LISTS[doc["kind"]]] += documents.stored_companies(doc.get("text") or "")
    return found


def _typed_options(store: Store, run: Mapping[str, Any], document_ids: list[str]) -> dict[str, Any]:
    """What the source run was asked, the saved defaults of that day included: every field, so that one left empty stays
    empty. Without what its list documents added (those are read again from the documents at each tick, so a deleted
    list takes its names with it) and without what the scout sets itself."""
    typed = RunOptions.model_validate(run.get("options") or {}).model_dump()
    for name in _OWN:
        typed.pop(name, None)
    for name, listed in _list_entries(store, document_ids).items():
        if typed.get(name) and listed:
            gone = {_fold(entry) for entry in listed}
            typed[name] = [entry for entry in typed[name] if _fold(entry) not in gone]
    return typed


def _saved(settings: Settings) -> RunOptions:
    """The workspace's saved defaults as they are now, on their own."""
    from . import localprofile, tenancy     # at call time: tenancy is the layer above

    return tenancy.with_saved_defaults(localprofile.read(settings)["profile"], RunOptions())


def _options(store: Store, settings: Settings, watch: sqlite3.Row, document_ids: list[str]) -> RunOptions:
    """One run's options: those of the approved run; what only narrows as it stands today (the saved exclusions, and the
    list documents read again); and the scout's own ceilings. No review pause: there is nobody to answer it."""
    options = RunOptions.model_validate(json.loads(watch["options_json"]))
    listed = _list_entries(store, document_ids)
    listed["exclusions"] = [*_saved(settings).exclusions, *listed["exclusions"]]
    update: dict[str, Any] = {name: _merged(getattr(options, name), entries)
                              for name, entries in listed.items() if entries}
    update.update(review=False, thorough=False, include_seen=False, budget_eur=watch["budget_eur"],
                  max_minutes=watch["max_minutes"])
    return options.model_copy(update=update)


def _merged(typed: list[str], listed: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for entry in (*typed, *listed):
        if entry.strip():
            seen.setdefault(_fold(entry), entry.strip())
    return list(seen.values())[:_MAX_LIST]


def _content_key(store: Store, run: Mapping[str, Any]) -> str:
    """What the run's reading of the seller is filed under: its playbook's key, else the newest derived model's."""
    key = (run.get("strategy") or {}).get("content_key")
    if key:
        return str(key)
    row = store.row("SELECT content_key FROM seller_models WHERE status='derived' AND CASE WHEN json_valid(json) "
                    "THEN json_extract(json, '$.seller_domain') END=? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                    (str((run.get("model") or {}).get("seller_domain", "")),))
    return str(row["content_key"]) if row else ""


def _approve_from_run(store: Store, run: Mapping[str, Any], document_ids: list[str]) -> None:
    """Where the seller has approved no version for this website yet, the ones this run searched with become the
    approved ones: keeping a run scouting is that approval, and later runs start from them (docs/adr/0025)."""
    website = run["website"]
    site = seller_key(website)
    model_id, playbook_id = approved_ids(store, website)
    key = _content_key(store, run)
    # what the model was read from, so that deleting one of these deletes it: never a target or exclusion list
    read_from = {d["id"] for d in store.list_documents() if d["kind"] not in _LISTS}
    document_ids = [i for i in document_ids if i in read_from]
    if not model_id:
        try:
            model = ProductModel.model_validate(run.get("model"))
        except ValidationError:
            raise WatchRefused("no_model", "This run holds no Product Model to search from. Run the search again, "
                                           "then keep that run scouting.") from None
        store.save_seller_model(key, {**model.model_dump(), "seller_site": site, "removed": {},
                                      "documents": document_ids}, status="approved", document_ids=document_ids)
    loaded = load_strategy(run.get("strategy"))
    if not playbook_id and loaded is not None and loaded.segments:
        store.save_strategy(key, {**run["strategy"], "seller_site": site}, status="approved",
                            document_ids=document_ids)


# ── what a run of a scout does not take up again ─────────────────────────────


class _StandingKnown(memory.KnownDomains):
    """The companies a scout's run leaves alone: what the workspace remembers, what the scout's earlier runs assessed
    and turned away, and what one that stopped before delivering had found. Without the last two a weekly run would pay
    again, every week, for the same companies."""

    def __init__(self, seller_domain: str, remembered: Mapping[str, Mapping[str, Any]],
                 turned_away: Callable[[], dict[str, str]], undelivered: Callable[[], dict[str, str]]) -> None:
        super().__init__(seller_domain, remembered)
        self._read = turned_away, undelivered
        self._left = frozenset({*turned_away(), *undelivered()})
        self._declined: dict[str, None] = {}        # in the order the run met them

    def __contains__(self, domain: object) -> bool:
        if super().__contains__(domain):
            return True
        if isinstance(domain, str) and domain in self._left:
            self._declined[domain] = None
            return True
        return False

    def skipped(self) -> list[Rejected]:
        out = super().skipped()
        if not self._declined:
            return out
        # the names as the stored runs have them now: one an erasure took out since this run began stays out
        turned, found = (read() for read in self._read)
        for domain in self._declined:
            if domain in found:
                out.append(Rejected(company_name=found[domain], domain=domain, reason_code="already_delivered",
                                    reason=_FOUND_BEFORE, stage="standing"))
            elif domain in turned:
                out.append(Rejected(company_name=turned[domain], domain=domain, reason_code="not_attempted",
                                    reason=_TURNED_AWAY, stage="standing"))
        return out


def standing_id(store: Store, run_id: str) -> str:
    """The scout a run was started by; "" for any other run."""
    return str(store.run_extras(run_id).get("watch_id") or "")


def standing_run_ids(store: Store) -> set[str]:
    return {row["run_id"] for row in store.rows("SELECT run_id FROM watch_runs")}


def _runs_of(store: Store, watch_id: str) -> list[tuple[str, bool]]:
    """The runs whose results speak for a scout — the run it was made from, its own, and every run that continued one of
    those — each with whether it searched with versions the scout has since replaced. A continuation searches with its
    predecessor's model, so it is as old as what it continues."""
    watch = store.row("SELECT source_run_id FROM watches WHERE id=?", (watch_id,))
    ran = store.rows("SELECT run_id FROM watch_runs WHERE watch_id=?", (watch_id,))
    found: dict[str, bool] = {}
    for run_id in [*([watch["source_run_id"]] if watch else []), *(row["run_id"] for row in ran)]:
        old = False
        while run_id and run_id not in found:
            extras = store.run_extras(run_id)
            old = found[run_id] = old or extras.get(_SUPERSEDED) == watch_id
            run_id = str(extras.get("continued_by") or "")
    return list(found.items())


def _turned_away(store: Store, watch_id: str, now: datetime) -> dict[str, str]:
    """Company domain → name, for what this scout's runs of the last while turned away on merit, judged by the versions
    it searches with now. A rule's rejection is not held: it is the rule's verdict, not the company's, and a rule still
    on turns the company away again by itself. Read from the runs' stored results, so it ages out with them."""
    since = _iso(now - timedelta(days=TURNED_AWAY_DAYS))
    found: dict[str, str] = {}
    for run_id, superseded in _runs_of(store, watch_id):
        if superseded:
            continue
        row = store.row("SELECT result_json FROM runs WHERE id=? AND created_at>=?", (run_id, since))
        for entry in _json(row["result_json"] if row else None, {}).get("rejected") or []:
            if entry.get("reason_code") in _ON_MERIT and entry.get("stage") != RULE_STAGE and entry.get("domain"):
                found[entry["domain"]] = entry.get("company_name") or entry["domain"]
    return found


def _undelivered(store: Store, watch_id: str) -> dict[str, str]:
    """Company domain → name, for the leads of this scout's runs that ended without delivering. Company memory is told
    only at delivery, so without this the next slot would find them as new and pay for them again."""
    found: dict[str, str] = {}
    for run_id, _superseded in _runs_of(store, watch_id):
        row = store.row("SELECT result_json FROM runs WHERE id=? AND status IN ('failed','cancelled','interrupted')",
                        (run_id,))
        for lead in _json(row["result_json"] if row else None, {}).get("leads") or []:
            company = lead.get("company") or {}
            if company.get("domain"):
                found[company["domain"]] = company.get("name") or company["domain"]
    return found


def known_companies(store: Store, settings: Settings, options: RunOptions, seller_domain: str,
                    watch_id: str) -> memory.KnownDomains:
    """``memory.known_companies``, and for a scout's run also what the scout's earlier runs leave it not to take up."""
    if not watch_id:
        return memory.known_companies(store, settings, options, seller_domain)
    remembered = ({row["company_key"]: row for row in memory.companies(store) if row["skipped"]}
                  if memory.remembers(settings) else {})
    since = datetime.now(timezone.utc)
    return _StandingKnown(seller_domain, remembered, lambda: _turned_away(store, watch_id, since),
                          lambda: _undelivered(store, watch_id))


# ── creating and changing a scout ────────────────────────────────────────────


def _check_terms(settings: Settings, terms: Terms) -> None:
    budget_cap = max(Hosting.max_budget_eur, settings.budget_eur)       # local mode's own clamp (tenancy.clamp_options)
    minutes_cap = max(Hosting.max_minutes, settings.max_minutes)
    ceiling = settings.unattended_month_eur
    if terms.cadence_days not in CADENCES:
        raise WatchRefused("bad_terms", "A standing scout runs every 1, 7, 14 or 30 days.")
    # written so that NaN, which compares false with everything, is refused
    if not MIN_BUDGET_EUR <= terms.budget_eur <= budget_cap:
        raise WatchRefused("bad_terms", f"One run's budget is between €{MIN_BUDGET_EUR:.2f} and €{budget_cap:.2f}.")
    if not 1 <= terms.max_minutes <= minutes_cap:
        raise WatchRefused("bad_terms", f"One run takes between 1 and {minutes_cap:g} minutes at most.")
    if not terms.budget_eur <= terms.month_cap_eur <= ceiling:
        raise WatchRefused("bad_terms", f"The monthly ceiling is at least one run's budget and at most €{ceiling:.2f}, "
                                        "the ceiling for all standing scouts together (PHIUTO_UNATTENDED_MONTH_EUR).")
    for name, most in (("PHIUTO_DAY_EUR", settings.day_eur), ("PHIUTO_MONTH_EUR", settings.month_eur)):
        if 0 < most < terms.budget_eur:         # 0 is no ceiling
            raise WatchRefused("bad_terms", f"One run's budget is more than this workspace may spend at all, €{most:.2f} "
                                            f"({name}), so this scout could never run. Lower its budget.")


def first_of(store: Store, run: Mapping[str, Any] | None) -> Mapping[str, Any]:
    """The run a chain of continuations began with, {} where it is gone: a continuation's own ceilings are what the
    stopped run had left, not what the seller gives one search."""
    seen: set[str] = set()
    while run and (before := str((run.get("extras") or {}).get("continues") or "")) and before not in seen:
        seen.add(before)
        run = store.get_run(before)
    return run or {}


def default_terms(store: Store, settings: Settings, run: Mapping[str, Any] | None, cadence_days: int | None = None,
                  budget_eur: float | None = None, max_minutes: float | None = None,
                  month_cap_eur: float | None = None) -> Terms:
    """The terms asked for, with what was left out filled in: the ceilings the search was first given, weekly, and a
    month's worth of runs within the ceiling for all scouts."""
    own = first_of(store, run).get("options") or {}
    cadence = cadence_days if cadence_days is not None else 7
    budget = budget_eur if budget_eur is not None else own.get("budget_eur") or settings.budget_eur
    minutes = max_minutes if max_minutes is not None else own.get("max_minutes") or settings.max_minutes
    if month_cap_eur is None:
        per_month = math.ceil(31 / cadence) if cadence in CADENCES else 1
        month_cap_eur = min(round(budget * per_month, 2), settings.unattended_month_eur)
    return Terms(cadence, budget, minutes, month_cap_eur)


def _already_kept(store: Store, run_id: str) -> bool:
    """Whether a scout repeats this run's search already: one made from it, one that started it, or either of a run it
    continued. A second one would pay for the same search twice."""
    seen: set[str] = set()
    while run_id and run_id not in seen:
        seen.add(run_id)
        extras = store.run_extras(run_id)
        if store.row("SELECT 1 FROM watches WHERE source_run_id=? OR id=?", (run_id, str(extras.get("watch_id") or ""))):
            return True
        run_id = str(extras.get("continues") or "")
    return False


def _keepable(store: Store, settings: Settings, run_id: str, terms: Terms) -> dict[str, Any]:
    """The run ``run_id``, if it can be kept scouting on these terms."""
    run = store.get_run(run_id) if run_id else None
    if run is None:
        raise WatchRefused("not_found", "There is no such run in this workspace.")
    if run["status"] != "done":
        raise WatchRefused("not_finished", "Only a finished run can be kept scouting.")
    if not settings.memory:
        raise WatchRefused("memory_off", "Company memory is switched off (PHIUTO_MEMORY), so a later run could not "
                                         "leave out what you already have. Switch it on to keep a search scouting.")
    _check_terms(settings, terms)
    if not isolated_site(run["website"]) or not run.get("model"):
        raise WatchRefused("no_model", "This run holds no Product Model to search from. Run the search again, then "
                                       "keep that run scouting.")
    if _already_kept(store, run_id):
        raise WatchRefused("already_watched", "This search is already kept scouting.")
    if store.row("SELECT COUNT(*) AS n FROM watches")["n"] >= settings.watch_max:
        raise WatchRefused("too_many", f"This workspace holds {settings.watch_max} standing scouts at most "
                                       "(PHIUTO_WATCH_MAX). Delete one first.")
    return run


def create(store: Store, settings: Settings, run_id: str, terms: Terms, *, confirm: bool, now: datetime) -> str:
    """Keep a finished run scouting, and return the scout's id. Without ``confirm`` nothing is written: the refusal
    carries the terms in words, for the seller to read before they say yes."""
    run = _keepable(store, settings, run_id, terms)
    if not confirm:
        raise WatchRefused("confirm_needed", terms.sentence(settings.unattended_month_eur) + (
            f"{_OTHER_VERSIONS}, not with what this run used." if _searched_otherwise(store, run) else ""))
    watch_id = uuid.uuid4().hex[:12]
    # From reading the run to writing the last copy of it, one transaction that holds the file's write lock: an erasure
    # cannot land in between and then be undone by a copy read before it. It also makes two yeses at once one scout.
    with store.tx() as db:
        run = _keepable(store, settings, run_id, terms)
        document_ids = _documents(store, (run.get("extras") or {}).get("document_ids"))
        _approve_from_run(store, run, document_ids)
        loaded = load_strategy(run.get("strategy"))
        searched_with_one = loaded is not None and bool(loaded.segments)
        model_id, strategy_id = _versions(store, run["website"], "" if searched_with_one else _NO_PLAYBOOK)
        db.execute(
            "INSERT INTO watches(id,created_at,state,website,options_json,documents_json,source_run_id,model_id,"
            "strategy_id,cadence_days,budget_eur,max_minutes,month_cap_eur,next_due_at) "
            "VALUES(?,?,'active',?,?,?,?,?,?,?,?,?,?,?)",
            (watch_id, _iso(now), run["website"],
             json.dumps(_typed_options(store, run, document_ids), ensure_ascii=False), json.dumps(document_ids), run_id,
             model_id, strategy_id, terms.cadence_days, terms.budget_eur, terms.max_minutes, terms.month_cap_eur,
             _iso(now + timedelta(days=terms.cadence_days))))
    return watch_id


def change(store: Store, settings: Settings, watch_id: str, *, cadence_days: int | None = None,
           budget_eur: float | None = None, max_minutes: float | None = None,
           month_cap_eur: float | None = None) -> None:
    """New terms. Spending less applies at once, to the next run's date too; spending more, or more often, waits for
    :func:`approve`."""
    asked = {"cadence_days": cadence_days, "budget_eur": budget_eur, "max_minutes": max_minutes,
             "month_cap_eur": month_cap_eur}
    with store.tx():        # read and written as one: a tick or a pause in between would be written over
        row = _get(store, watch_id)
        old = _terms(row)
        new = replace(old, **{name: value for name, value in asked.items() if value is not None})
        _check_terms(settings, new)
        raised = (new.cadence_days < old.cadence_days or new.budget_eur > old.budget_eur
                  or new.max_minutes > old.max_minutes or new.month_cap_eur > old.month_cap_eur)
        state, reason, due = row["state"], row["reason"], row["next_due_at"]
        if raised and state != "stopped":
            state, reason = "needs_approval", "ceiling_raised"
        if new.cadence_days > old.cadence_days:
            due = _iso(datetime.fromisoformat(due) + timedelta(days=new.cadence_days - old.cadence_days))
        store.write("UPDATE watches SET cadence_days=?, budget_eur=?, max_minutes=?, month_cap_eur=?, state=?, reason=?, "
                    "next_due_at=? WHERE id=?", (new.cadence_days, new.budget_eur, new.max_minutes, new.month_cap_eur,
                                                 state, reason, due, watch_id))


def approve(store: Store, settings: Settings, watch_id: str, *, confirm: bool, now: datetime) -> None:
    """The seller's yes to a scout that waits for one: its terms as they stand, and the versions approved today."""
    row = _get(store, watch_id)
    if row["state"] != "needs_approval":
        raise WatchRefused("nothing_to_approve", "This standing scout is not waiting for an approval.")
    terms = _terms(row)
    _check_terms(settings, terms)
    model_id, strategy_id = _versions(store, row["website"], row["strategy_id"])
    if not model_id:
        raise WatchRefused("no_model", "No approved Product Model for this site is left. Delete this scout, run the "
                                       "search again and keep that run scouting.")
    changed = (model_id, strategy_id) != (row["model_id"], row["strategy_id"])
    if not confirm:
        raise WatchRefused("confirm_needed", terms.sentence(settings.unattended_month_eur) + (
            f"{_OTHER_VERSIONS}." if changed else ""))
    due = min(row["next_due_at"], _iso(now + timedelta(days=terms.cadence_days)))
    with store.tx():
        approved = store.write("UPDATE watches SET state='active', reason='', failures=0, model_id=?, strategy_id=?, "
                               "next_due_at=? WHERE id=? AND state='needs_approval'",
                               (model_id, strategy_id, due, watch_id))
        # what was turned away was judged by the old versions, and the new ones may keep it. Noted on each run, so that
        # a continuation made of one of them later is known to be as old
        if approved and changed:
            for run_id, _superseded in _runs_of(store, watch_id):
                store.set_run_extras(run_id, {**store.run_extras(run_id), _SUPERSEDED: watch_id})


def pause(store: Store, watch_id: str) -> None:
    """A running scout stops being due. One that waits for approval keeps waiting: a pause is no way around it."""
    _get(store, watch_id)
    store.write("UPDATE watches SET state='paused', reason='by_you' WHERE id=? AND state='active'", (watch_id,))


def resume(store: Store, watch_id: str, now: datetime) -> None:
    with store.tx():        # one step: a ceiling raised in between must wait for its approval, not be resumed past it
        row = _get(store, watch_id)
        if row["state"] == "needs_approval":
            raise WatchRefused("needs_approval", REASONS[row["reason"]])
        if row["state"] != "paused":
            raise WatchRefused("not_paused", "This standing scout is not paused.")
        store.write("UPDATE watches SET state='active', reason='', failures=0, next_due_at=? WHERE id=?",
                    (max(row["next_due_at"], _iso(now)), watch_id))


def run_now(store: Store, watch_id: str, now: datetime) -> str:
    """Make an active scout due at once, for :func:`run_one` to tick; returns when it was due before."""
    reconcile(store, now)       # a claim or a run nothing stands behind any more does not hold it
    with store.tx():            # one step: a slot another process claims in between must not come due a second time
        row = _get(store, watch_id)
        if row["state"] != "active":
            raise WatchRefused("not_active", REASONS.get(row["reason"], "This standing scout is not active."))
        if row["running_run_id"]:
            raise WatchRefused("running", "This standing scout is running now.")
        store.write("UPDATE watches SET next_due_at=? WHERE id=?", (_iso(now), watch_id))
    return row["next_due_at"]


def remove(store: Store, watch_id: str) -> str:
    """Delete a scout; returns the run it has in progress, or "". Its spend stays counted against the month."""
    row = _get(store, watch_id)
    store.write("DELETE FROM watches WHERE id=?", (watch_id,))
    running = row["running_run_id"]
    return "" if running.startswith(_CLAIM) else running


def listing(store: Store, settings: Settings, now: datetime) -> dict[str, Any]:
    """Every scout with what it did last and what it spent this month, and the ceiling over them all."""
    month = _month(now)
    scouts = []
    with store.tx() as db:
        for row in db.execute("SELECT * FROM watches ORDER BY created_at, id").fetchall():
            last = db.execute("SELECT outcome, new_count FROM watch_runs WHERE watch_id=? AND settled=1 "
                              "ORDER BY scheduled_at DESC LIMIT 1", (row["id"],)).fetchone()
            # a company is delivered once, so the runs that found someone have to stay within reach of the scout
            found = db.execute("SELECT w.run_id, w.scheduled_at, w.new_count FROM watch_runs w JOIN runs r ON "
                               "r.id=w.run_id WHERE w.watch_id=? AND w.new_count>0 ORDER BY w.scheduled_at DESC LIMIT ?",
                               (row["id"], _FINDS_LISTED)).fetchall()
            running = row["running_run_id"]
            scouts.append({
                "id": row["id"], "created_at": row["created_at"], "state": row["state"],
                "reason": REASONS.get(row["reason"], ""), "website": row["website"],
                "cadence_days": row["cadence_days"], "budget_eur": row["budget_eur"],
                "max_minutes": row["max_minutes"], "month_cap_eur": row["month_cap_eur"],
                "next_due_at": row["next_due_at"] if row["state"] == "active" else "",
                "running_run_id": "" if running.startswith(_CLAIM) else running, "failures": row["failures"],
                # both are the last slot's: one a ceiling skipped found nobody, whatever the last run itself had found
                "last_run_id": row["last_run_id"], "last_outcome": last["outcome"] if last else "",
                "last_new_count": last["new_count"] if last else row["last_new_count"],
                "found": [dict(run) for run in found],
                "month_spent_eur": round(_spent(db, month, row["id"]), 2)})
        total = _spent(db, month)
    return {"watches": scouts, "month_spent_eur": round(total, 2), "month_ceiling_eur": settings.unattended_month_eur,
            "max_watches": settings.watch_max, "cadences": list(CADENCES), "scheduler": settings.scheduler}


# ── running ──────────────────────────────────────────────────────────────────


def starter(runs: Any, **extras: Any) -> Start:
    """The local workspace's ordinary admission path (``tenancy.Runs.start``) as :func:`run_due` calls it."""
    from .tenancy import LOCAL

    return lambda website, options, own: runs.start(LOCAL, website, options, extras={**own, **extras})


def run_due(store: Store, settings: Settings, start: Start, *, now: datetime, only: str = "") -> list[Tick]:
    """One tick: clear what ended without saying so, then start what is due, one standing run at a time.

    Without a usable key nothing is claimed: a missing key is no failure of a scout."""
    reconcile(store, now)
    if not settings.has_key:
        return []
    due = store.rows("SELECT id FROM watches WHERE state='active' AND next_due_at<=? AND (?='' OR id=?) "
                     "ORDER BY next_due_at, created_at, id", (_iso(now), only, only))
    ticks = [_tick(store, settings, row["id"], start, now) for row in due]
    return [tick for tick in ticks if tick is not None]


def run_one(store: Store, settings: Settings, start: Start, watch_id: str, *, now: datetime) -> Tick:
    """"Run now": one scout, under the same ceilings and admission as a scheduled tick. Where nothing was started the
    schedule is as it was: asking must neither move the next run nor leave one to start at the next tick."""
    due = run_now(store, watch_id, now)
    ticks = run_due(store, settings, start, now=now, only=watch_id)
    tick = ticks[0] if ticks else Tick(watch_id, "busy" if settings.has_key else "no_key")
    if tick.outcome != "started":
        # not while somebody holds the scout: another process's tick claimed it, and the schedule is that tick's
        store.write("UPDATE watches SET next_due_at=? WHERE id=? AND running_run_id=''", (due, watch_id))
    return tick


def _set_state(store: Store, watch_id: str, state: str, reason: str) -> Tick:
    store.write("UPDATE watches SET state=?, reason=? WHERE id=? AND state='active'", (state, reason, watch_id))
    return Tick(watch_id, state)


def _busy(store: Store) -> bool:
    """Whether any run of this workspace is being executed right now, by this process or another."""
    from .tenancy import claimed_elsewhere

    return any(claimed_elsewhere(store.path.parent, run_id) for run_id in store.active_run_ids())


def _tick(store: Store, settings: Settings, watch_id: str, start: Start, now: datetime) -> Tick | None:
    from .tenancy import RunRefused

    watch = store.row("SELECT * FROM watches WHERE id=?", (watch_id,))
    if watch is None:
        return None
    if not settings.memory:
        return _set_state(store, watch_id, "paused", "memory_off")
    if _versions(store, watch["website"], watch["strategy_id"]) != (watch["model_id"], watch["strategy_id"]):
        return _set_state(store, watch_id, "needs_approval", "versions_changed")
    try:
        options = _options(store, settings, watch, _run_documents(store, _json(watch["documents_json"], [])))
    except (ValueError, ValidationError):
        return _set_state(store, watch_id, "stopped", "unreadable")
    # the saved brief too where the scout has none: a workspace that has turned to hiring is not searched for unattended
    if recruiting_refusal(options.brief or _saved(settings).brief, *options.persona_titles):
        return _set_state(store, watch_id, "paused", "acceptable_use")
    if _busy(store):
        return Tick(watch_id, "busy")

    token = _CLAIM + uuid.uuid4().hex[:12]
    verdict, slot = _reserve(store, settings, watch_id, token, now)
    if verdict != "reserved":
        return Tick(watch_id, verdict) if verdict else None
    try:
        # Read again, not the copy from before the reservation: taking the write lock may have waited for another
        # writer, an erasure among them, and a run must not be started with what was read before it.
        fresh = _get(store, watch_id)
        document_ids = _run_documents(store, _json(fresh["documents_json"], []))
        extras = {"watch_id": watch_id, "document_ids": document_ids, "refresh": False,
                  "strategy": "off" if fresh["strategy_id"] in ("", _NO_PLAYBOOK) else "auto"}
        run_id = start(fresh["website"], _options(store, settings, fresh, document_ids), extras)
    except RunRefused as exc:
        if exc.code in {"workspace_busy", "at_capacity", "spend_ceiling"}:
            # nothing ran and nothing is wrong with the scout: the slot is given back, due again when there is room. A
            # full day or month (PHIUTO_DAY_EUR, PHIUTO_MONTH_EUR) counted as a failure paused the scout after three
            _give_back(store, watch_id, slot, token)
            if exc.code != "spend_ceiling":
                return Tick(watch_id, "busy")
            if watch["reason"] != exc.code:         # it can last the rest of a month: said once, and shown on the scout
                log.warning("standing scout %s waits: the workspace's spending ceiling has no room for it", watch_id)
                store.write("UPDATE watches SET reason=? WHERE id=? AND state='active'", (exc.code, watch_id))
            return Tick(watch_id, exc.code)
        log.warning("standing scout %s was refused a run: %s", watch_id, exc.code)
        _close(store, watch_id, slot, token, outcome="not_started", cost=0.0, failed=True)
        return Tick(watch_id, "failed")
    except Exception as exc:        # noqa: BLE001 — one scout's fault must not stop the tick; the type only
        log.error("standing scout %s could not start a run: %s", watch_id, type(exc).__name__)
        _close(store, watch_id, slot, token, outcome="not_started", cost=0.0, failed=True)
        return Tick(watch_id, "failed")
    lease = _iso(now + timedelta(minutes=watch["max_minutes"], seconds=_RUN_GRACE_S))
    with store.tx() as db:
        db.execute("UPDATE watch_runs SET run_id=? WHERE watch_id=? AND scheduled_at=? AND run_id=?",
                   (run_id, watch_id, slot, token))
        db.execute("UPDATE watches SET running_run_id=?, lease_until=?, reason=CASE WHEN state='active' THEN '' ELSE "
                   "reason END WHERE id=? AND running_run_id=?", (run_id, lease, watch_id, token))
    return Tick(watch_id, "started", run_id)


def _next_due(slot: str, cadence_days: int, now: datetime) -> str:
    """The slot after ``slot`` that is still ahead: slots that were missed are not made up one after another."""
    step = timedelta(days=cadence_days)
    due = datetime.fromisoformat(slot) + step
    if due <= now:
        due += step * ((now - due) // step + 1)
    return _iso(due)


def _reserve(store: Store, settings: Settings, watch_id: str, token: str, now: datetime) -> tuple[str, str]:
    """Claim a due slot and reserve its run's whole budget, in one transaction: ``("reserved", slot)``; a verdict and no
    run for a slot that is skipped; ``("", "")`` when somebody else has it."""
    stamp, month = _iso(now), _month(now)
    with store.tx() as db:
        watch = db.execute("SELECT * FROM watches WHERE id=?", (watch_id,)).fetchone()
        if watch is None:
            return "", ""
        if db.execute("SELECT 1 FROM watches WHERE id<>? AND running_run_id<>'' AND lease_until>=?",
                      (watch_id, stamp)).fetchone():
            return "busy", ""
        slot = watch["next_due_at"]
        claimed = db.execute(
            "UPDATE watches SET running_run_id=?, lease_until=?, next_due_at=? WHERE id=? AND state='active' "
            "AND next_due_at<=? AND (running_run_id='' OR lease_until<?)",
            (token, _iso(now + timedelta(seconds=_START_LEASE_S)), _next_due(slot, watch["cadence_days"], now),
             watch_id, stamp, stamp)).rowcount
        if claimed != 1:
            return "", ""
        budget = watch["budget_eur"]
        verdict = "reserved"
        if _spent(db, month, watch_id) + budget > watch["month_cap_eur"] + 1e-9:
            verdict = "month_cap"
        elif _spent(db, month) + budget > settings.unattended_month_eur + 1e-9:
            verdict = "workspace_cap"
        held = budget if verdict == "reserved" else 0.0
        written = db.execute(
            "INSERT OR IGNORE INTO watch_runs(watch_id,scheduled_at,run_id,month,reserved_eur,settled,outcome) "
            "VALUES(?,?,?,?,?,?,?)", (watch_id, slot, token if held else "", month, held, 0 if held else 1,
                                      "" if held else verdict)).rowcount
        if not held or not written:
            db.execute("UPDATE watches SET running_run_id='', lease_until='' WHERE id=?", (watch_id,))
        return (verdict, slot) if written else ("", "")


def _give_back(store: Store, watch_id: str, slot: str, token: str) -> None:
    """A slot whose run was not admitted: due again, and nothing reserved."""
    with store.tx() as db:
        db.execute("DELETE FROM watch_runs WHERE watch_id=? AND scheduled_at=? AND run_id=?", (watch_id, slot, token))
        db.execute("UPDATE watches SET running_run_id='', lease_until='', next_due_at=? WHERE id=? AND running_run_id=?",
                   (slot, watch_id, token))


# ── how a run ends ───────────────────────────────────────────────────────────


def _close(store: Store, watch_id: str, slot: str, ran: str, *, outcome: str, cost: float,
           failed: bool | None, new_count: int | None = None) -> None:
    """Settle one slot, once. ``failed`` None (a run cancelled or cut off by a restart) neither counts towards a pause
    nor resets it."""
    with store.tx() as db:
        if db.execute("UPDATE watch_runs SET cost_eur=?, settled=1, outcome=?, new_count=? "
                      "WHERE watch_id=? AND scheduled_at=? AND settled=0",
                      (cost, outcome, new_count, watch_id, slot)).rowcount != 1:
            return
        db.execute("UPDATE watches SET running_run_id='', lease_until='' WHERE id=? AND running_run_id=?",
                   (watch_id, ran))
        if not ran.startswith(_CLAIM):
            db.execute("UPDATE watches SET last_run_id=?, last_new_count=? WHERE id=?", (ran, new_count, watch_id))
        if failed is False:
            db.execute("UPDATE watches SET failures=0 WHERE id=?", (watch_id,))
        elif failed:
            db.execute("UPDATE watches SET failures=failures+1 WHERE id=?", (watch_id,))
            db.execute("UPDATE watches SET state='paused', reason='failures' WHERE id=? AND state='active' "
                       "AND failures>=?", (watch_id, MAX_FAILURES))


def _settle(store: Store, slot: sqlite3.Row, run: Mapping[str, Any] | None, cost_eur: float | None) -> None:
    """A slot's run has ended. ``cost_eur`` None: nobody measured it here, so what the finished result says, and for any
    other ending the whole reservation."""
    status = run["status"] if run else "abandoned"
    result = (run or {}).get("result") or {}
    new_count, outcome = None, status
    if status == "done":
        new_count = len(result.get("leads") or [])
        ended = (result.get("gap_report") or {}).get("termination")
        # one its own ceiling stopped before it found anyone has not found that there is nobody new
        outcome = ("failed" if ended == "error" else "done" if new_count else ended if ended in _CUT_SHORT
                   else "nothing_new")
        cost_eur = result.get("total_cost_eur") if cost_eur is None else cost_eur
    if not isinstance(cost_eur, (int, float)) or not math.isfinite(cost_eur) or cost_eur < 0:
        cost_eur = slot["reserved_eur"]
    # somebody's choice, or a restart of the server: neither says anything about the scout
    failed = None if outcome in {"cancelled", "interrupted"} else outcome not in {"done", "nothing_new"}
    _close(store, slot["watch_id"], slot["scheduled_at"], slot["run_id"], outcome=outcome, cost=float(cost_eur),
           failed=failed, new_count=new_count)


def run_ended(store: Store, run_id: str, cost_eur: float) -> None:
    """The engine's word that a run has ended, with what its meter counted. Nothing for a run no scout started, and
    nothing for one a shutdown cut short (its row is not final yet; :func:`reconcile` charges the reservation). Never
    raises: a run's own ending must not be replaced by a fault in the bookkeeping."""
    try:
        slot = store.row("SELECT * FROM watch_runs WHERE run_id=? AND settled=0", (run_id,))
        if slot is None:
            return
        run = store.get_run(run_id)
        if run is not None and run["status"] in TERMINAL:
            _settle(store, slot, run, cost_eur)
    except Exception as exc:        # noqa: BLE001 — see the docstring; the type only
        log.error("the standing run %s could not be settled: %s", run_id, type(exc).__name__)


def reconcile(store: Store, now: datetime) -> None:
    """Settle the slots whose end nobody reported — a crash, a restart, a tick that died between reserving and
    starting — and free their scouts. A run another process still holds, or one inside its lease, is left alone. A scout
    due later than its cadence allows (it was scheduled while the machine's clock was wrong) is brought back."""
    from .tenancy import claimed_elsewhere

    for row in store.rows("SELECT id, cadence_days, next_due_at FROM watches"):
        latest = _iso(now + timedelta(days=row["cadence_days"]))
        if row["next_due_at"] > latest:
            store.write("UPDATE watches SET next_due_at=? WHERE id=? AND next_due_at=?",
                        (latest, row["id"], row["next_due_at"]))
    for slot in store.rows("SELECT * FROM watch_runs WHERE settled=0 ORDER BY scheduled_at"):
        watch = store.row("SELECT running_run_id, lease_until FROM watches WHERE id=?", (slot["watch_id"],))
        expired = watch is None or watch["running_run_id"] != slot["run_id"] or watch["lease_until"] < _iso(now)
        if slot["run_id"].startswith(_CLAIM):
            if expired:
                _close(store, slot["watch_id"], slot["scheduled_at"], slot["run_id"], outcome="abandoned",
                       cost=slot["reserved_eur"], failed=True)
            continue
        run = store.get_run(slot["run_id"])
        if run is not None and run["status"] not in TERMINAL:
            if not expired or claimed_elsewhere(store.path.parent, slot["run_id"]):
                continue
            store.mark_interrupted(slot["run_id"])
            run = store.get_run(slot["run_id"])
        _settle(store, slot, run, None)


# ── erasure ──────────────────────────────────────────────────────────────────


def erase(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """``watches``' erasure hook (``tables``): the options hold words somebody typed. The name goes from all of them, and
    a company listed by its own domain that IS the person (a sole trader's, spelling their name) goes from the lists, as
    company memory forgets it. A row that no longer parses is deleted: nothing can run it, and it cannot be shown to
    hold nobody."""
    def is_the_person(entry: Any) -> bool:
        # the hook is handed registrable domains; whose name the site spells is read off the company's own key, which
        # for a customer of a hosting platform is not the platform's
        return registrable_domain(str(entry)) in domains and memory.spells_name(memory.company_key(str(entry)), scrub)

    changed = 0
    for row in db.execute("SELECT id, options_json FROM watches").fetchall():
        try:
            options = json.loads(row["options_json"])
        except ValueError:
            changed += db.execute("DELETE FROM watches WHERE id=?", (row["id"],)).rowcount
            continue
        # by the rules of a run's own options (``scrub.options``): a list entry that names the person goes whole, since
        # what would be left of it names no company and a tick would search for it; an entry that merely holds the same
        # letters is another company, and dropping it would un-exclude it
        kept = {name: [e for e in value if not (name in _COMPANY_LISTS and is_the_person(e))]
                if isinstance(value, list) else value for name, value in options.items()}
        cleaned = scrub.options(kept)
        if cleaned != options:
            changed += db.execute("UPDATE watches SET options_json=? WHERE id=?",
                                  (json.dumps(cleaned, ensure_ascii=False), row["id"])).rowcount
    return changed
