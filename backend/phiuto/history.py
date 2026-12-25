"""What earlier runs of this workspace cost and yielded, remembered as counts (docs/adr/0029).

Two loops that need no model: the estimate a seller approves is priced from what this workspace's own runs spent, and
discovery starts with the sources that paid before. Everything is a count, shrunk toward the shipped constant and
bounded, so a workspace with no history behaves as if this module were not there. Nothing here is a score or filters a
company — history changes order and estimates — and nothing leaves the workspace's own file. A public scout neither
reads nor writes it, and fixture runs and live runs are never mixed.

No row names a person: seam names, counts and euros; hashes of queries (never their words) and of leads; hosts and
register names; the organisation number and website of a limited company; and list-page addresses, which any erasure
blanks. Every read and write here is an optimisation: one that fails is logged by type and costs the run nothing.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import statistics
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import marks
from .adaptive import Ledger
from .config import Settings
from .htmltext import fold_letters, valid_orgnr
from .models import Company, Lead, Plan, Rejected, now_iso, short_id
from .namesafe import LEGAL_FORMS, safe_url
from .plan import _EST
from .redact import without_personnummer
from .registers import RegisterHit
from .store import Store
from .tables import Scrub
from .urls import isolated_site, registrable_domain

log = logging.getLogger("phiuto.history")

# -- what a unit of work costs --------------------------------------------------------------------
PRIOR_RUNS = 3              # the shipped constant is worth this many runs beside the measured median
MIN_RUNS = 3                # comparable runs before the estimate is priced from history at all
WINDOW = 20                 # the newest comparable runs a median is taken over
BOUNDS = (0.25, 4.0)        # a learned unit cost stays within these multiples of the shipped one
# spent before the plan the seller is shown, so never part of its estimate (as in ``Store.estimate_calibration``)
_PRE_PLAN = ("product.model", "doc.transcribe", "strategy.")
# nor is the thorough search, which a seller ticks for one run and no plan counts: priced into the search's unit it
# would make every later ordinary estimate several times too high
_UNPLANNED = ("seed.deep",)
# which of the plan's constants (``plan._EST``) a seam's spend belongs to, by the start of its name. A seam named by
# none of them is work done per company read, so it is priced with the assessment.
_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("seed_query", ("seed.", "search.", "plan.discovery", "plan.followup", "directory.", "replan.", "register.")),
    ("people", ("page.find_people", "people.")),
    ("signals", ("signals.", "signal.", "jobs.")),
    ("approach", ("approach.",)),
    ("study_themes", ("reddit.themes", "hackernews.themes")),
    ("study_search", ("reddit.search", "linkedin.company")),
)
_OTHER_GROUP = "assess"
# what drives each group's cost, as ``seam_costs`` records it
_DRIVER = {"seed_query": "searches asked", "assess": "companies read", "people": "companies that fit",
           "signals": "companies that fit", "approach": "leads drafted", "study_themes": "runs",
           "study_search": "searches asked"}
_COUNTED_CALLS = {"seed_query": ("seed.search", "search."),       # the calls that are the units
                  "approach": ("approach.draft",), "study_search": ("reddit.search", "linkedin.company")}

# -- what a source yielded ------------------------------------------------------------------------
HALF_LIFE_DAYS = 90.0       # an observation this old weighs half as much
RUN_WEIGHT = 0.5            # a past run's company counts half of one read by the run in hand
CAP = 40.0                  # the most a source's history is ever worth, in companies
FIT_PRIOR_WEIGHT = 8        # ``yields.YieldEstimator``'s own
PROVEN_PAGES = 3            # list pages of earlier runs mined before anything is searched

# -- websites of register rows --------------------------------------------------------------------
CONFIRMED_DAYS = 180        # a confirmed website is believed this long, then confirmed again
FAILED_DAYS = 14            # a failed lookup is not repeated this long
# the legal forms that are not a limited company: a partner's or an owner's own name can be all there is to one
_UNLIMITED_FORMS = frozenset({"hb", "handelsbolag", "kb", "kommanditbolag", "llp", "lp", "kg", "ohg", "i/s"})
_LIMITED_FORMS = frozenset(LEGAL_FORMS) - _UNLIMITED_FORMS


def remembers(settings: Settings) -> bool:
    """Whether this server, for this run, keeps and reads history at all: never for a public visitor."""
    return settings.history and not settings.visitor


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _age_days(ts: str, now: datetime) -> float:
    try:
        then = datetime.fromisoformat(ts)
    except ValueError:
        return float("inf")
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return max(0.0, (now - then).total_seconds() / 86400)


# ── the cost of a run ────────────────────────────────────────────────────────────────────────────

def group_of(seam: str) -> str:
    """The plan constant a seam's spend is priced under; "" for work no estimate counts."""
    if seam.startswith(_PRE_PLAN + _UNPLANNED):
        return ""
    return next((group for group, starts in _GROUPS if seam.startswith(starts)), _OTHER_GROUP)


def shrunk(values: Sequence[float], default: float) -> float:
    """``(n·median + k·default) / (n + k)``, held within :data:`BOUNDS` of the default; the default for no values."""
    n = len(values)
    if not n:
        return default
    unit = (n * statistics.median(values) + PRIOR_RUNS * default) / (n + PRIOR_RUNS)
    return min(BOUNDS[1] * default, max(BOUNDS[0] * default, unit))


@dataclass(frozen=True)
class UnitCosts:
    """What the plan's estimate is priced with. ``units`` is None until :data:`MIN_RUNS` runs are on record: the plan
    then uses its own constants and the whole-run correction it always had."""

    runs: int = 0                                  # comparable runs on record, at most WINDOW
    units: Mapping[str, float] | None = None       # EUR per planned unit, by the keys of ``plan._EST``

    @property
    def priced_runs(self) -> int:
        return self.runs if self.units is not None else 0

    @property
    def basis(self) -> str:
        """What the estimate rests on, for the preview's sentence; "" for a workspace with no run on record."""
        if self.units is not None:
            return f" (from your last {self.runs} runs)"
        return " (default estimate)" if self.runs else ""


def unit_costs(store: Store | None, settings: Settings) -> UnitCosts:
    """EUR per planned unit from the newest comparable runs: per group, the median over runs of what the group's seams
    cost divided by what that run's plan had counted on, shrunk toward the shipped constant. Dividing by the PLANNED
    count is deliberate: the preview is as often wrong about how many there will be as about what one costs."""
    if store is None or not remembers(settings):
        return UnitCosts()
    try:
        runs = store.rows("SELECT run_id, planned_json FROM run_records WHERE comparable=1 AND offline=? "
                          "ORDER BY ts DESC, rowid DESC LIMIT ?", (int(settings.offline), WINDOW))
        if len(runs) < MIN_RUNS:
            return UnitCosts(runs=len(runs))
        ids = [row["run_id"] for row in runs]
        spent: dict[tuple[str, str], float] = {}
        for row in store.rows(f"SELECT run_id, seam, cost_eur FROM seam_costs WHERE run_id IN "
                              f"({','.join('?' * len(ids))})", tuple(ids)):
            key = (row["run_id"], group_of(row["seam"]))
            spent[key] = spent.get(key, 0.0) + float(row["cost_eur"])
        planned = {row["run_id"]: json.loads(row["planned_json"]) for row in runs}
        units = {group: shrunk([spent.get((run_id, group), 0.0) / planned[run_id][group]
                                for run_id in ids if planned[run_id].get(group, 0) > 0], default)
                 for group, default in _EST.items()}
    except (sqlite3.Error, ValueError, TypeError, AttributeError) as exc:
        log.error("what earlier runs cost could not be read: %s", type(exc).__name__)
        return UnitCosts()
    return UnitCosts(runs=len(ids), units=units)


# ── what the sources yielded ─────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class SourceHistory:
    """What discovery starts from: empty for a workspace with no history, and every consumer then behaves as before."""

    prior_rate: float | None = None                                      # share of read companies that counted
    assessed: Mapping[str, float] = field(default_factory=dict)          # by origin, discounted
    counted: Mapping[str, float] = field(default_factory=dict)
    list_pages: tuple[str, ...] = ()                                     # to mine first, best first


def family(query: str) -> str:
    """What a query is remembered by: a hash of its distinct words, in no order. Never the words — a query can name one
    of the seller's customers."""
    words = sorted(set(re.findall(r"\w+", fold_letters(query).casefold())))
    return hashlib.sha256(" ".join(words).encode()).hexdigest()[:16]


def _same_market(recorded: str, countries: Collection[str]) -> bool:
    # no country to go by (a place the geo table cannot read) is no market to compare with: it meets only its like, or
    # one market's list pages and yields would steer a search of another
    if not recorded or not countries:
        return not recorded and not countries
    return bool(set(recorded.split(",")) & set(countries))


def source_history(store: Store | None, settings: Settings, countries: Collection[str], *, multiplier: int,
                   now: datetime | None = None) -> SourceHistory:
    """The yields of earlier runs in (or partly in) ``countries`` — with none, of runs that had none either — each
    observation weighed :data:`RUN_WEIGHT` and halved every :data:`HALF_LIFE_DAYS`. A company the seller has since
    marked a bad fit counts as a miss of the source that found it ("already a customer" does not: that source was right
    about the fit)."""
    if store is None or not remembers(settings):
        return SourceHistory()
    now = now or _now()
    try:
        rows = store.rows("SELECT run_id, ts, kind, key, country, candidates, fit, miss, delivered, leads_json, page "
                          "FROM yield_obs WHERE offline=? AND kind IN ('origin','list_host') ORDER BY ts, rowid",
                          (int(settings.offline),))
        if not rows:
            return SourceHistory()
        bad = {pair for m in marks.judging(store, "company_fit") if m.mark == "bad_fit" and m.reason != "already_customer"
               for pair in _as_found(store, m)}
        assessed: dict[str, float] = {}
        counted: dict[str, float] = {}
        hosts: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not _same_market(row["country"], countries):
                continue
            weight = RUN_WEIGHT * 0.5 ** (_age_days(row["ts"], now) / HALF_LIFE_DAYS)
            wrong = sum((row["run_id"], lead_id) in bad for lead_id in json.loads(row["leads_json"]))
            delivered = max(0, row["delivered"] - wrong)
            read = row["fit"] + row["miss"]
            if row["kind"] == "origin":
                assessed[row["key"]] = assessed.get(row["key"], 0.0) + weight * read
                counted[row["key"]] = counted.get(row["key"], 0.0) + weight * delivered
                continue
            host = hosts.setdefault(row["key"], {"read": 0.0, "weighed": 0.0, "delivered": 0, "page": ""})
            host["read"] += weight * read
            host["weighed"] += weight * delivered
            host["delivered"] += delivered
            host["page"] = row["page"] or host["page"]
            host["dry"] = row["candidates"] == 0          # rows come oldest first: the newest look decides
    except (sqlite3.Error, ValueError, TypeError) as exc:
        log.error("what earlier runs' sources yielded could not be read: %s", type(exc).__name__)
        return SourceHistory()

    for origin, total in assessed.items():
        if total > CAP:
            assessed[origin], counted[origin] = CAP, counted[origin] * CAP / total
    total, hits = sum(assessed.values()), sum(counted.values())
    prior = None
    if total > 0:
        total, hits = (CAP, hits * CAP / total) if total > CAP else (total, hits)
        prior = (hits + FIT_PRIOR_WEIGHT / max(1, multiplier)) / (total + FIT_PRIOR_WEIGHT)
    paid = sorted((-(h["weighed"] + 1) / (h["read"] + 2), -h["weighed"], key, h["page"])
                  for key, h in hosts.items() if h["delivered"] > 0 and not h["dry"] and h["page"])
    return SourceHistory(prior_rate=prior, assessed=assessed, counted=counted,
                         list_pages=tuple(page for _w, _d, _key, page in paid[:PROVEN_PAGES]))


def _as_found(store: Store, mark: marks.MarkEvent) -> list[tuple[str, str]]:
    """The (run, lead) pairs a mark speaks of: the marked one and, where that run continues another, the same company in
    each run before it. A carried lead has a new id, and only the run that found it holds its id in what its sources
    yielded."""
    pairs, run_id, seen = [(mark.run_id, mark.lead_id)], mark.run_id, {mark.run_id}
    while mark.company_key and (run_id := str(store.run_extras(run_id).get("continues") or "")) and run_id not in seen:
        seen.add(run_id)
        pairs.append((run_id, short_id(run_id, mark.company_key)))
    return pairs


def _page_address(url: str) -> str:
    """A list page's address as it is kept: no query and no fragment (a search page's carries the words searched), and
    only the host where the path reads as a person's."""
    kept = url.split("#", 1)[0].split("?", 1)[0]
    return str(without_personnummer(safe_url(kept))) if kept.startswith(("https://", "http://")) else ""


def _yield_rows(countries: Collection[str], companies: Iterable[Company], counted: Mapping[str, str],
                fit: Collection[str], missed: Collection[str], ledger: Ledger,
                proven: Sequence[str]) -> list[dict[str, Any]]:
    """One row per source this run drew on. ``counted``: domain → lead id of the leads the goal counts."""
    rows: dict[tuple[str, str], dict[str, Any]] = {}

    def row(kind: str, key: str) -> dict[str, Any]:
        return rows.setdefault((kind, key), {"kind": kind, "key": key, "asked": 0, "candidates": 0, "fit": 0,
                                             "miss": 0, "delivered": 0, "leads": [], "page": ""})

    for query, stat in ledger.queries.items():
        entry = row("query_family", family(query))
        entry["asked"] += stat.pages
        entry["candidates"] += stat.accepted
        entry["fit"] += stat.fit
        entry["miss"] += stat.miss
    for company in {c.domain: c for c in companies}.values():
        if company.origin == "seller_list":                  # the seller's own names are not a source of discovery
            continue
        sources = [row("origin", company.origin)]
        via, _sep, key = company.found_via.partition(":")
        if via == "l":
            listed = row("list_host", key)
            listed["asked"] = 1
            address = _page_address(company.source_url)
            if address and (not listed["page"] or len(address) < len(listed["page"])):
                listed["page"] = address
            sources.append(listed)
        elif via == "q" and company.domain in counted:
            row("query_family", family(key))["delivered"] += 1
        if company.register_name:
            sources.append(row("register", company.register_name))
        for entry in sources:
            entry["candidates"] += 1
            entry["fit"] += company.domain in fit
            entry["miss"] += company.domain in missed
            if company.domain in counted:
                entry["delivered"] += 1
                entry["leads"].append(counted[company.domain])
    # a proven page that was mined again and gave nothing: that look counts, or it would be mined for ever
    for url in proven:
        host = isolated_site(url)
        if host and ("list_host", host) not in rows:
            row("list_host", host)["asked"] = 1
    market = ",".join(sorted(countries))
    return [{**entry, "country": market} for entry in rows.values()]


_erasure_hooks_run = 0       # in this process: a repeated request adds no row to the erasure index


def erasure_mark(store: Store | None) -> tuple[int, int]:
    """Changes when a person is erased. A run takes it before it reads anything about companies; what it read is not
    written once the mark has moved (:func:`record_run`, :func:`remember_site`), or an erasure made while it ran would
    be undone from the run's own copy."""
    if store is None:
        return 0, 0
    try:
        row = store.row("SELECT COUNT(*) AS n FROM erasure_index")
    except (sqlite3.Error, AttributeError) as exc:      # AttributeError: a stand-in that only looks like a store
        log.error("the erasure index could not be read: %s", type(exc).__name__)
        return -1, -1
    return _erasure_hooks_run, int(row["n"]) if row is not None else 0


def record_run(store: Store | None, settings: Settings, run_id: str, *, plan: Plan, termination: str, reviewed: bool,
               countries: Collection[str], companies: Iterable[Company], leads: Sequence[Lead],
               fit: Collection[str], missed: Collection[str], lines: Mapping[str, Any],
               failed: Mapping[str, int], assessed: int, fits: int, ledger: Ledger,
               erased_since: tuple[int, int], proven: Sequence[str] = (), partial: bool = False) -> None:
    """What a finished run cost by seam and yielded by source, written once.

    ``lines`` is the meter's cost lines and ``failed`` the calls that failed, which are not units of work. ``fit`` and
    ``missed`` are the domains the run judged (``discover.judged``). A run prices later estimates only if it ran its
    course: one that assessed no company shows nothing of what one costs, one a ceiling cut short never spent what its
    plan counted on, one that did a part of it only (``partial``: a continuation, a standing scout's run) neither, and
    one whose lead count was changed at the plan pause is left out as ``Store.estimate_calibration`` leaves it out.
    ``erased_since``: the run's :func:`erasure_mark`; after an erasure no list host or page address is written."""
    if store is None or not remembers(settings):
        return
    try:
        preview = plan.preview
        planned = dict(preview._planned) if preview is not None else {}
        groups = {seam: group_of(seam) for seam in lines}
        done = {seam: max(0, line.calls - failed.get(seam, 0)) for seam, line in lines.items()}
        # a free tier's line counts results, not calls, so it is no unit of work
        calls = {group: sum(n for seam, n in done.items() if groups[seam] == group and seam.startswith(starts)
                            and lines[seam].model != "free source")
                 for group, starts in _COUNTED_CALLS.items()}
        drivers = {"assess": assessed, "people": fits, "signals": fits, "study_themes": 1, **calls}
        spent = sum(float(line.est_eur) for seam, line in lines.items() if groups[seam])
        comparable = (not partial and termination in ("goal_satisfied", "diminishing_returns") and bool(planned)
                      and spent > 0 and assessed > 0
                      and (not reviewed or bool(preview and preview.same_count_at_review)))
        # the leads the goal counts: with a named person, or every fitting company in a run that names nobody
        counted = {l.company.domain: l.id for l in leads
                   if (l.person is not None if settings.people else l.status == "company_only")}
        yields = _yield_rows(countries, companies, counted, fit, missed, ledger, proven)
        stamp, manifest = marks.version_stamp(settings)
        ts, offline = now_iso(), int(settings.offline)
        with store.tx():
            if erasure_mark(store) != erased_since:      # read before the erasure: hosts and addresses are not written
                yields = [y for y in yields if y["kind"] != "list_host"]
            store.write("INSERT OR REPLACE INTO run_records(run_id,ts,offline,comparable,planned_json,manifest,"
                        "manifest_json) VALUES(?,?,?,?,?,?,?)",
                        (run_id, ts, offline, int(comparable), json.dumps(planned), stamp, manifest or "{}"))
            for seam, line in lines.items():
                group = groups[seam]
                store.write("INSERT OR REPLACE INTO seam_costs(run_id,ts,seam,calls,cost_eur,unit,units) "
                            "VALUES(?,?,?,?,?,?,?)",
                            (run_id, ts, seam, done[seam], float(line.est_eur), _DRIVER.get(group, ""),
                             int(drivers.get(group, 0))))
            for y in yields:
                store.write("INSERT OR REPLACE INTO yield_obs(run_id,ts,offline,kind,key,country,asked,candidates,fit,"
                            "miss,delivered,leads_json,page) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (run_id, ts, offline, y["kind"], y["key"], y["country"], y["asked"], y["candidates"],
                             y["fit"], y["miss"], y["delivered"], json.dumps(y["leads"]), y["page"]))
    except Exception as exc:    # a run that found its leads is not failed by the note about what they cost
        log.error("what the run cost and yielded was not remembered: %s", type(exc).__name__)


# ── the websites of register rows ────────────────────────────────────────────────────────────────

def _site_key(hit: RegisterHit) -> str:
    """The organisation number a website may be remembered under, or "" — only a limited company's. A sole trader's
    number is the owner's personal identity number, and a partnership can be nothing but its partners' names."""
    orgnr = " ".join(hit.orgnr.split())
    words = {w.replace(".", "").replace("/", "") for w in re.findall(r"[\w./]+", hit.name.casefold())}
    if without_personnummer(orgnr) != orgnr or re.search(r"[A-Za-z]", orgnr) or not words & _LIMITED_FORMS:
        return ""
    digits = re.sub(r"\D", "", orgnr)
    if len(digits) < 7 or (hit.country == "SE" and not valid_orgnr(digits)):
        return ""
    return digits


def remembered_site(store: Store | None, settings: Settings, hit: RegisterHit, run_id: str,
                    now: datetime | None = None) -> tuple[str, str] | None:
    """``(website, how it was confirmed)`` from an EARLIER run, ``("", "")`` for a lookup that lately failed, or None
    when the website is to be looked up."""
    key = _site_key(hit)
    if store is None or not key or not remembers(settings):
        return None
    try:
        row = store.row("SELECT website, how, ts FROM resolved_sites WHERE orgnr=? AND country=? AND offline=? "
                        "AND run_id<>?", (key, hit.country, int(settings.offline), run_id))
    except sqlite3.Error as exc:
        log.error("a remembered website could not be read: %s", type(exc).__name__)
        return None
    if row is None or _age_days(row["ts"], now or _now()) >= (CONFIRMED_DAYS if row["website"] else FAILED_DAYS):
        return None
    return str(row["website"]), str(row["how"])


def remember_site(store: Store | None, settings: Settings, hit: RegisterHit, run_id: str, website: str,
                  how: str, *, erased_since: tuple[int, int]) -> None:
    """Keep what a lookup found — ``website`` "" for one that found nothing. Nothing is kept once somebody has been
    erased since ``erased_since``: the page it rests on was read before."""
    key = _site_key(hit)
    if store is None or not key or not remembers(settings):
        return
    try:
        with store.tx():
            if erasure_mark(store) == erased_since:
                store.write("INSERT OR REPLACE INTO resolved_sites(orgnr,country,offline,website,how,run_id,ts) "
                            "VALUES(?,?,?,?,?,?,?)",
                            (key, hit.country, int(settings.offline), website, how, run_id, now_iso()))
    except sqlite3.Error as exc:
        log.error("a website was not remembered: %s", type(exc).__name__)


# ── erasure (``tables``) ─────────────────────────────────────────────────────────────────────────

def erase_yields(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """``yield_obs``'s erasure hook. A list page's path can spell a name in ways no text match is sure to find, so every
    address goes (the search finds the page again); a list host that is one of the person's domains goes whole."""
    global _erasure_hooks_run
    _erasure_hooks_run += 1
    changed = db.execute("UPDATE yield_obs SET page='' WHERE page<>''").rowcount
    for row in db.execute("SELECT DISTINCT key FROM yield_obs WHERE kind='list_host'").fetchall():
        if registrable_domain(row["key"]) in domains:
            changed += db.execute("DELETE FROM yield_obs WHERE kind='list_host' AND key=?", (row["key"],)).rowcount
    return changed


def erase_sites(db: sqlite3.Connection, scrub: Scrub, domains: frozenset[str]) -> int:
    """``resolved_sites``'s erasure hook: a remembered website on one of the person's domains is forgotten and looked
    up afresh."""
    changed = 0
    for row in db.execute("SELECT DISTINCT website FROM resolved_sites WHERE website<>''").fetchall():
        if registrable_domain(row["website"]) in domains:
            changed += db.execute("DELETE FROM resolved_sites WHERE website=?", (row["website"],)).rowcount
    return changed


# ── the report: `python -m phiuto history <workspace>` ───────────────────────────────────────────

_WORKSPACE_ID = re.compile(r"[a-f0-9]{12}")       # as ``tenancy``: the id becomes a path component


def report(conn: sqlite3.Connection) -> dict[str, Any]:
    """What the runs cost by seam and which sources paid — counts only. A database written before history was kept
    reports nothing."""
    held = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def read(table: str, sql: str) -> list[dict[str, Any]]:
        return [dict(row) for row in conn.execute(sql)] if table in held else []

    runs = read("run_records", "SELECT COUNT(*) AS recorded, COALESCE(SUM(comparable), 0) AS comparable, "
                               "COUNT(DISTINCT manifest) AS engine_versions FROM run_records")
    seams = read("seam_costs", "SELECT seam, unit, COUNT(*) AS runs, SUM(calls) AS calls, ROUND(SUM(cost_eur), 4) AS "
                               "cost_eur, SUM(units) AS units FROM seam_costs GROUP BY seam, unit ORDER BY "
                               "SUM(cost_eur) DESC, seam")
    for line in seams:
        line["cost_eur_per_unit"] = round(line["cost_eur"] / line["units"], 6) if line["units"] else None
    sources = read("yield_obs", "SELECT kind, key, COUNT(*) AS runs, SUM(asked) AS asked, SUM(candidates) AS "
                                "candidates, SUM(fit) AS fit, SUM(miss) AS miss, SUM(delivered) AS delivered FROM "
                                "yield_obs GROUP BY kind, key ORDER BY SUM(delivered) DESC, SUM(fit) DESC, kind, key")
    sites = read("resolved_sites", "SELECT COALESCE(SUM(website<>''), 0) AS confirmed, "
                                   "COALESCE(SUM(website=''), 0) AS not_found FROM resolved_sites")
    return {"runs": runs[0] if runs else {"recorded": 0, "comparable": 0, "engine_versions": 0},
            "seams": seams, "sources": sources,
            "websites": sites[0] if sites else {"confirmed": 0, "not_found": 0}}


def workspace_report(data_dir: Path, workspace: str) -> dict[str, Any]:
    """:func:`report` of one workspace of ``data_dir``, opened read-only; ``ValueError`` when there is none."""
    if workspace != "local" and not _WORKSPACE_ID.fullmatch(workspace):
        raise ValueError("a workspace is \"local\" or the twelve-character id `python -m phiuto admin workspaces` lists")
    path = (data_dir if workspace == "local" else data_dir / "ws" / workspace) / "phiuto.sqlite3"
    if not path.is_file():
        raise ValueError(f"there is no store at {path}")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        return {"workspace": workspace, **report(conn)}
    except sqlite3.Error as exc:
        raise ValueError(f"{path} could not be read ({type(exc).__name__})") from None
    finally:
        conn.close()
