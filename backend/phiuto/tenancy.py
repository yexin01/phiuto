"""Workspaces and the run supervisor — isolation by file, governance in one place (``docs/adr/0011``).

**Isolation is by file, not by column.** One directory per workspace holds its SQLite database, its
Scrapling adaptive store and its uploads. ``Store``'s queries carry no tenant column, so a forgotten
``WHERE`` cannot leak; the payload cache and the fingerprints are per workspace, which is what
``identity/12`` requires for person pages; deleting a workspace is deleting a directory. The engine
needs no change, because everything it touches hangs off ``ctx.s.data_dir`` and every run gets its
own copy of ``Settings`` pointing there.

**The operator's key lives here and nowhere else.** ``run_settings`` carries it, unchanged, from the
``Settings`` read once from the environment at boot into each per-run copy, in memory, for the life
of one run. It is never written to a store, an event, a log line or an exception message, and the
engine that holds it is dropped the moment its task ends.

**One process, one instance.** Approvals, keys and tasks are in memory. After a restart nothing
stands behind a ``running`` row, so ``reconcile_on_boot`` closes it as ``interrupted`` — honestly,
with a final event, and with whatever it had found still exportable.

``Runs`` is loop-affine: call it from the event loop (async routes), never from a worker thread.

**One workspace's broken file is that workspace's problem.** A database that cannot be read (a bad
restore, a root-owned file, disk damage) is logged by its id and skipped by every walk over all
workspaces — the boot reconcile, the retention sweep, the operator's erase and backup — so it can
neither keep the service from starting nor stop the others from being swept.

**Public mode: one anonymous scout, one workspace, caps per service and per visitor**
(``docs/superpowers/plans/2026-09-28-phiuto-v1-public-scout.md``). ``Runs.start_public`` mints a
workspace per run and a share token for it (ledger Ruling 16 REVISED): the control plane keeps the
token's SHA-256 against the run, so the token is the only way back to the scout, and the engine's run id
stays internal. A per-workspace cap on a fresh workspace caps nothing, so admission is service-wide — a
daily € ceiling in which every running scout is RESERVED at its whole budget until its cost settles it
(conservatively, :data:`SETTLE_SAFETY`), and the global run slots — and per visitor, in memory: one live
scout, and a share of the day (Ruling 17 REVISED). The per-address start limits are the routes'
(``auth.PUBLIC_RATE_LIMITS``). A scout stuck past its own time is cancelled by a watchdog (Ruling 19) and
abandoned if its teardown never returns, and an anonymous workspace is deleted whole after
``Hosting.anon_retention_days``, each deletion recorded by its ids (Ruling 39).
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import hashlib
import hmac
import json
import logging
import math
import os
import re
import shutil
import sqlite3
import threading
import time
import uuid
from collections import Counter
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterator, Literal, Mapping, Sequence

from pydantic import ValidationError

from . import __version__, continuation
from .config import Settings
from .control import (
    ControlError, ControlPlane, over_ceiling, previous_erasure_peppers, reserve_workspace_spend,
    settle_workspace_spend, spend_window, workspace_run_cost,
)
from .geo import MAX_MARKETS, canonical_market
from .hosting import Hosting
# what the watchdog writes on a scout's ledger when it stops it (Ruling 19): keycheck's, so the classifier that reads
# a run's text back into a code knows the sentence
from .keycheck import OVERTIME as _OVERTIME
from .llm import PROVIDER_HEALTH
from .models import RunOptions
# re-exported: the public plane owns these two names now (architecture plan §5 rule 5), and every caller that
# imported them from here keeps working
from .publicplane import AdmissionReason, PublicScout
from .publicview import PUBLIC_VOCAB
from .scoutbrief import CompanyInputs
from .store import LOST_ERROR, LOST_MESSAGE, TERMINAL, WORKSPACE_LEDGER, Store, without_named
from .store import fingerprint_keys

try:
    import fcntl
except ImportError:          # not POSIX: run claims are then not taken (see claim_run)
    fcntl = None             # type: ignore[assignment]

if TYPE_CHECKING:
    from .engine import Engine

log = logging.getLogger("phiuto.tenancy")
# One INFO line per public scout at its start and at its end (ledger Ruling 66(b)): the operator's record of what ran —
# the internal run id (never a token), its status, what it settled at and how long it took; ids and numbers only.
# ``python -m phiuto serve`` turns this logger on in public mode; the rest of the log stays at WARNING.
scout_log = logging.getLogger("phiuto.scouts")

LOCAL = "local"                       # the one implicit workspace of local mode: the data dir itself
_WORKSPACE_ID = re.compile(r"[a-f0-9]{12}")      # used with fullmatch — "$" would let a trailing newline through
_RUN_ID = re.compile(r"[a-f0-9]{12}")
_DB_NAME = "phiuto.sqlite3"
_ADAPTIVE_NAME = "adaptive.sqlite3"           # Scrapling's adaptive store; see _fingerprints_for
_WORKSPACE_FILES = (_DB_NAME, _ADAPTIVE_NAME)
_MAX_LIST, _MAX_BRIEF, _MAX_LEADS = 500, 4000, 50
_MAX_CAPACITY = 1000                  # first conversations a week; the 30/60/90 targets are computed from it
_RUN_CLAIMS = "run-locks"
# Hosted: how long a run may sit at a review pause while other clients wait for a run slot. A
# parked run holds its slot (and whatever browser its seller crawl started) for as long as the engine
# waits — 45 minutes a pause — so without this three idle review tabs refuse every other tenant.
PARKED_LIMIT_S = 10 * 60.0
# Public mode: what an ended scout's reservation settles to is its larger known cost — the live meter or the row's
# snapshot — times this. The meter counts euros it was told about, and today it is told too little: the SDK's own
# retries and timed-out calls are billed but never metered, and web_search_preview is priced low
# (docs/security/HANDOFF-v1-public-mode.md §6 "Meter under-counts"; ledger Ruling 37). Settled at the bare meter,
# the day handed back money the operator's bill never got back, and the bill could pass PHIUTO_MAX_DAILY_SPEND_EUR.
# The one place this factor lives: L1 lowers it once the meter charges every attempt. Until then the ceiling bounds
# what admission RESERVES (1 x budget a scout), not the worst-case bill: a scout's real bill may reach this factor
# times its meter, so scouts running together can bill up to about 1.5 x what the gate reserved for them, and a day
# can settle above its ceiling (review B1b-2 N-4; the operator documentation must say so until L1 lands).
SETTLE_SAFETY = 1.5
# Public mode: the tasks the service keeps alive per global run slot — its running scouts plus the ones the watchdog
# abandoned (Runs._abandon) whose hung teardown has not ended. Abandoning frees a slot, not the task nor the Chromium
# whose close hung, so if teardowns hang every time, each slot would shed one live task per watchdog-and-abandon
# period until a restart, each holding a browser's memory (review B1b-1 M-1). At this bound new scouts meet
# "concurrency" until one of those tasks ends.
TASKS_PER_SLOT = 2

# The operator's pause: while a file of this name exists in the data directory, a public server admits no new scout.
PAUSE_FILE = "PAUSED"

RefusalCode = Literal["workspace_busy", "at_capacity", "daily_limit", "no_key", "budget_paused", "visitor_busy",
                      "visitor_share", "spend_ceiling", "storage"]
EngineFactory = Callable[[Settings, Store], "Engine"]

# refusal sentences that more than one admission path says; the two a visitor can meet are the public vocabulary's
_NO_KEY = "OPENAI_API_KEY is not set. Put it in backend/.env and restart — or start with PHIUTO_OFFLINE=1."
_RESTARTING = PUBLIC_VOCAB["closing"]
_NO_SLOT = PUBLIC_VOCAB["concurrency"]
# how a public admission refuses, by the reason Runs._gate gives (Ruling 17 REVISED for the visitor's two), in the
# sentence the public vocabulary has for that reason — the one the site's contract test reads (B2 REVISION 11)
_PUBLIC_REFUSALS: dict[str, tuple[RefusalCode, str]] = {
    "closing": ("at_capacity", _RESTARTING),
    "visitor_busy": ("visitor_busy", PUBLIC_VOCAB["visitor_busy"]),
    "daily_cap": ("budget_paused", PUBLIC_VOCAB["daily_cap"]),
    "visitor_share": ("visitor_share", PUBLIC_VOCAB["visitor_share"]),
    # its own code: room frees only as retention removes scouts, so a page must not say "try again in a minute"
    "storage": ("storage", PUBLIC_VOCAB["storage"]),
    "concurrency": ("at_capacity", _NO_SLOT),
}
# the refusals a retry the same day cannot pass: the service's day is spent, or the visitor's share of it
_UNTIL_TOMORROW: frozenset[str] = frozenset({"budget_paused", "visitor_share", "spend_ceiling"})
# a visitor's delete of a scout another delete, or the retention sweep, is removing right now
_BEING_REMOVED = "This scout is being deleted right now. Try again in a minute."
_RETRY_AFTER_S = 60


class RunRefused(Exception):
    """A run that was not started, with a reason the client can act on. Never carries a key. ``decided_at``: the
    moment on the clock that decided it (``Runs``' own, the control plane's day), which :attr:`retry_after_s`
    counts from; ``None`` reads the wall clock."""

    def __init__(self, code: RefusalCode, message: str, *, decided_at: datetime | None = None) -> None:
        super().__init__(message)
        self.code, self.message, self.decided_at = code, message, decided_at

    @property
    def http_status(self) -> int:
        """429 for everything that passes with time — a busy workspace, a full service, a day's limit,
        public mode's paused day (``budget_paused``), a visitor's live scout (``visitor_busy``) or used-up
        share of the day (``visitor_share``) — so the route adds a ``Retry-After``; 400 for the one a retry
        cannot fix."""
        return 400 if self.code == "no_key" else 429

    @property
    def retry_after_s(self) -> int:
        """How long a client should wait before asking again (its ``Retry-After``): until the next UTC midnight for
        a paused day or a used-up visitor's share — both reset then (``Runs._visitor_totals``, the control plane's
        day), so it is that day's midnight, counted from :attr:`decided_at` — and a minute for everything that frees
        up as runs end. ``api.errors.from_refusal`` is its one reader."""
        if self.code not in _UNTIL_TOMORROW:
            return _RETRY_AFTER_S
        now = (self.decided_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        return max(1, math.ceil((midnight - now).total_seconds()))


# ── per-run settings ─────────────────────────────────────────────────────────


def production_user_agent(hosting: Hosting) -> str:
    contact = f"+{hosting.contact_url}; " if hosting.contact_url else ""
    return f"Phiuto/{__version__} ({contact}respects robots.txt)"


def _default_user_agent() -> str:
    """The ``Settings`` default — the one string that says "demo" and must never leave a hosted run."""
    return next(str(f.default) for f in dataclasses.fields(Settings) if f.name == "user_agent")


def hosted_user_agent(base: Settings, hosting: Hosting) -> str:
    """What a hosted run says it is. The operator's own ``PHIUTO_USER_AGENT`` when they set one — a
    deployment identifies itself under its own name and contact, and ``get_settings`` has already
    put that string on ``base`` — else the product string with the contact URL from ``Hosting``.
    Only the ``Settings`` default is replaced: it names a local demo, which a hosted run is not.

    A public scout always sends the product string (audit, B1c review boot-04): its contact is the one the boot gates
    checked (``PHIUTO_CONTACT_URL``, required there), and an override would replace it with one nobody checked."""
    if hosting.public or base.user_agent == _default_user_agent():
        return production_user_agent(hosting)
    return base.user_agent


def safety_identifier(workspace_id: str, user_id: str) -> str:
    """What a hosted run sends OpenAI as ``safety_identifier`` (``llm.py`` reads it from
    ``Settings.extra``): a stable hash of two random ids, 64 hex characters. It lets the provider tell
    one client's run from another even though every client now spends the SAME operator key — OpenAI's
    abuse handling then acts on that one client, not on the operator's one key that every other
    client's run also depends on — without Phiuto handing over an e-mail address or a workspace name.

    A public scout sends ``safety_identifier("public", Runs._visitor_tag(ip))`` (ledger Ruling 27): one
    stable identifier per visitor — every scout of one address's rate-limit bucket sends the same one —
    and no address is recoverable from it, because the tag is keyed by ``PHIUTO_SECRET``."""
    return hashlib.sha256(f"{workspace_id}:{user_id}".encode("utf-8", "replace")).hexdigest()[:64]


def _run_budget(base: Settings, hosting: Hosting) -> float:
    """One run's budget ceiling on an internet-facing server: the operator's default envelope, under the
    service's ceiling. :func:`run_settings` gives every such run this, and a public scout reserves exactly
    this against the day (``Runs.start_public``) — one expression, so the two cannot drift apart."""
    return min(base.budget_eur, hosting.max_budget_eur)


def _run_minutes(base: Settings, hosting: Hosting) -> float:
    """One run's wall clock on an internet-facing server, the same way: what :func:`run_settings` gives the
    run, and what the public watchdog allows it before its grace (``Runs._arm_watchdog``)."""
    return min(base.max_minutes, hosting.max_minutes)


def _market_places(market: Sequence[str]) -> list[str]:
    """A public scout's geographies (C1): ``market`` as given, duplicates merged, when it is at most
    ``geo.MAX_MARKETS`` places each already a canonical name — ``canonical_market`` answers it with itself — and a
    ``ValueError`` otherwise. The route turns what a visitor typed into these names and refuses the rest in words
    (``api.bodies.market_or_400``); this is the second check, where the options are built, so no other caller can
    hand the engine a visitor's own text. Counted before duplicates merge, as the route counts."""
    places = list(market)
    if len(places) > MAX_MARKETS or not all(isinstance(p, str) and canonical_market(p) == p for p in places):
        raise ValueError(f"A scout's market is at most {MAX_MARKETS} canonical place names (geo.MARKETS).")
    return list(dict.fromkeys(places))


def run_settings(base: Settings, hosting: Hosting, ws_dir: Path, *,
                 safety_id: str = "") -> Settings:
    """The copy of ``Settings`` one run gets. The base object is never mutated and shares no list
    or dict with the copy.

    An internet-facing server (hosted or public) forces what a client must not be able to reach:
    evasion stays off, the default envelope stays under the service's ceilings, and the key is the
    operator's own from ``Settings``, in every mode. The User-Agent is the operator's ``PHIUTO_USER_AGENT`` when they set one
    (:func:`hosted_user_agent`), else the product string; the demo default never leaves such a run."""
    extra = dict(base.extra)
    if hosting.chromium_sandbox:
        extra["chromium_sandbox"] = "1"      # Hosting never travels into a run; this is how scraping.py learns it
    if safety_id:
        extra["safety_identifier"] = safety_id[:64]     # see safety_identifier(); llm.py sends it with each call
    changes: dict[str, Any] = {"data_dir": ws_dir, "extra": extra, "stealth_proxies": list(base.stealth_proxies)}
    if hosting.internet_facing:
        changes.update(
            stealth=False, stealth_proxies=[],
            user_agent=hosted_user_agent(base, hosting),
            budget_eur=_run_budget(base, hosting),
            max_minutes=_run_minutes(base, hosting))
    if hosting.public:
        # Ruling 15 (the founder's "Companies + roles only", 2026-09-28): an anonymous visitor's scout collects and
        # shows companies and the ROLE to reach — never a named person, a profile link or an opener addressed to
        # one — and its own text is written for that visitor. Named people stay with hosted mode, where a client
        # accepts processor terms. Reversible by these flags; hosted and local runs are untouched. The open-data APIs
        # are told the same checked contact the User-Agent carries (boot-04), not PHIUTO_CONTACT, which nothing checks.
        changes.update(people=False, linkedin_lookup=False, visitor=True, contact=hosting.contact_url)
    return dataclasses.replace(base, **changes)


def clamp_options(options: RunOptions, hosting: Hosting, base: Settings | None = None) -> RunOptions:
    """A NEW ``RunOptions`` inside the service's bounds; the caller's object is left alone.

    Local mode cannot configure the ceilings (``load_hosting`` reads them only for an internet-facing
    server), so there an envelope the operator set in ``backend/.env`` is never clamped below itself."""
    own = base if base is not None and not hosting.internet_facing else None
    budget_cap = max(hosting.max_budget_eur, own.budget_eur) if own else hosting.max_budget_eur
    minutes_cap = max(hosting.max_minutes, own.max_minutes) if own else hosting.max_minutes
    update: dict[str, Any] = {name: list(value[:_MAX_LIST]) for name, value in options if isinstance(value, list)}
    update["brief"] = options.brief[:_MAX_BRIEF]
    if options.n_leads is not None:
        update["n_leads"] = min(max(options.n_leads, 1), _MAX_LEADS)
    if options.capacity_per_week is not None:
        # the playbook multiplies it into its 30/60/90 targets: a negative one prints "Up to -160
        # first conversations", and a 4 000-digit one silently empties the plan
        update["capacity_per_week"] = min(max(options.capacity_per_week, 1), _MAX_CAPACITY)
    if options.budget_eur is not None:
        update["budget_eur"] = _ceiling(options.budget_eur, budget_cap)
    if options.max_minutes is not None:
        update["max_minutes"] = _ceiling(options.max_minutes, minutes_cap)
    return options.model_copy(update=update)


def with_saved_defaults(profile: Mapping[str, Any] | None, options: RunOptions) -> RunOptions:
    """``options`` with the workspace's saved defaults where the request said nothing: what a request did say wins,
    an empty list or text included. A saved profile that no longer validates is set aside whole (by its type only)."""
    if not profile:
        return options
    try:
        return RunOptions.model_validate({**profile, **options.model_dump(include=options.model_fields_set)})
    except ValidationError as exc:
        log.error("the saved run defaults no longer validate and were not applied: %s", type(exc).__name__)
        return options


def _ceiling(value: float, cap: float) -> float | None:
    """NaN is a legal JSON-ish literal to Starlette and a legal float to pydantic, and it compares
    false with everything: ``min``/``max`` hand it back, and every ``spent >= budget`` and
    ``elapsed > minutes`` after that never fires. It is treated as not given — the run then gets the
    service's default envelope, which is itself under the cap. The infinities clamp like any number."""
    return None if math.isnan(value) else min(max(value, 0.0), cap)


def _workspace_id(principal: Any) -> str:
    """``start`` takes the workspace id; a ``Principal`` that carries one is accepted as well."""
    if isinstance(principal, str):
        return principal
    for attr in ("workspace_id", "workspace"):
        value = getattr(principal, attr, None)
        if isinstance(value, str):
            return value
    raise ValueError("not a workspace id")


def _plain_json(extras: dict[str, Any]) -> dict[str, Any]:
    """Extras are written to the run row as JSON. A value that cannot be — a set, a Path, a pydantic
    model a route forgot to dump — is refused here, before the engine has created anything."""
    try:
        json.dumps(extras)
    except (TypeError, ValueError):
        raise ValueError("A run's extras must be plain JSON values: text, numbers, true/false, lists "
                         "and objects with text keys.") from None     # never echo the value
    return extras


# ── which process a run belongs to ───────────────────────────────────────────
# Local mode has two writers of var/phiuto.sqlite3: the server and `python -m phiuto run`. The boot
# reconcile closes every live row nothing in THIS process stands behind — which, without a claim,
# includes a run the terminal is still executing. So the process that executes a run holds an
# exclusive flock on <workspace dir>/run-locks/<run id>.lock, and the reconcile leaves a claimed run
# alone. The kernel drops the lock when the process dies, which is exactly when the row should close.
# An internet-facing server (hosted or public) is one process and `run` is refused there, but the operator's
# `admin erase` runs beside it: every server claims its runs, so that an erasure made elsewhere knows of them.


def _claim_path(ws_dir: Path, run_id: str) -> Path | None:
    return ws_dir / _RUN_CLAIMS / f"{run_id}.lock" if isinstance(run_id, str) and _RUN_ID.fullmatch(run_id) else None


def claim_run(ws_dir: Path, run_id: str) -> int | None:
    """This process's claim on a run it executes: an open descriptor holding the lock, for
    :func:`release_run`. ``None`` where no claim can be taken (no ``fcntl``, an unwritable dir) — the
    run then goes ahead unclaimed, as every run did before claims existed."""
    path = _claim_path(ws_dir, run_id)
    if fcntl is None or path is None:
        return None
    for _ in range(5):
        try:
            path.parent.mkdir(mode=0o700, exist_ok=True)
            fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        except OSError:
            return None
        # a look (:func:`claimed_elsewhere`) between the two calls holds the file for a moment, or has taken it for a dead
        # process's and removed it: a lock on a file nobody can find claims nothing
        with suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.path.samestat(os.fstat(fd), os.stat(path)):
                return fd
        os.close(fd)
        time.sleep(0.01)
    return None


def release_run(ws_dir: Path, run_id: str, fd: int | None) -> None:
    """Give a claim up once the run's row is final. Idempotent for ``None``."""
    if fd is None:
        return
    path = _claim_path(ws_dir, run_id)
    try:
        if path is not None:
            path.unlink(missing_ok=True)     # while still holding it: nobody can take over a stale file
    except OSError:
        pass
    finally:
        os.close(fd)


def claimed_elsewhere(ws_dir: Path, run_id: str) -> bool:
    """``True`` while another process — or another claim in this one — holds the run. A claim file
    that is not locked was left by a process that died; it is removed."""
    path = _claim_path(ws_dir, run_id)
    if fcntl is None or path is None:
        return False
    try:
        fd = os.open(path, os.O_RDWR)        # no O_CREAT: no file, no claim
    except OSError:
        return False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        path.unlink(missing_ok=True)
        return False
    finally:
        os.close(fd)


def searched_elsewhere(store: Store) -> set[str]:
    """The runs of this workspace that another process is working on. Nothing this one erases or deletes reaches the
    copies they hold in memory, and they may write them back: neither may be reported as finished while one is going."""
    ws_dir, ours = store.path.parent, store.going()
    if fcntl is None:           # no claims to read: every row that says it is going counts
        found = set(store.active_run_ids())
    else:
        found = {path.stem for path in (ws_dir / _RUN_CLAIMS).glob("*.lock") if claimed_elsewhere(ws_dir, path.stem)}
    return found - ours - store.going()     # ours, as they were before and after the claims were read


# What the workspace ledger is told when an erasure could not finish. ``Store._forget_adaptive``
# swallows every sqlite3.Error — a fingerprint store that is read-only, locked by a crawl that is
# still running, or damaged leaves the rows where they are — and an erasure that reports success it
# did not have is the one failure an erasure primitive must never have (see :func:`_fingerprint_note`).
_FINGERPRINTS_LEFT = ("An erasure request did not remove every layout fingerprint stored for the person's "
                      "company. Everything else the erasure reached was removed.")
_SEARCHES_GOING = ("An erasure request was made while a search run by another process was still going. It holds what "
                   "was read before the erasure and may write it back: the request is not finished until it is made "
                   "again after that search has ended.")


def _fingerprints_for(ws_dir: Path, company_domain: str) -> int | None:
    """How many adaptive fingerprints Scrapling's store holds for one company — the rows
    ``Store._forget_adaptive`` deletes — or ``None`` when that cannot be read at all.

    The predicate is the delete's own, so the count and the delete can never disagree about which
    rows belong to the company. A store that was never written has no ``storage`` table and holds
    nothing about anybody: that is zero, not a failure."""
    path = ws_dir / _ADAPTIVE_NAME
    if not path.is_file():
        return 0
    try:
        con = sqlite3.connect(str(path))
    except sqlite3.Error:
        return None
    try:
        row = con.execute("SELECT count(*) FROM storage WHERE identifier LIKE ? OR identifier LIKE ?",
                          fingerprint_keys(company_domain)).fetchone()
        return int(row[0])
    except sqlite3.OperationalError as exc:
        return 0 if "no such table" in str(exc) else None
    except (sqlite3.Error, TypeError, ValueError):
        return None
    finally:
        con.close()


def _fingerprint_note(ws_id: str, ws_dir: Path, company_domain: str, before: int | None) -> dict[str, int]:
    """What an erasure report owes about the fingerprint store, read from the file AFTER the erasure
    rather than believed: ``{}`` when the company's rows really are gone, otherwise
    ``fingerprints_failed`` — the rows still there, or ``1`` when the store could not be read at
    all, because an erasure that cannot show it happened is reported as one that did not — with
    ``fingerprints_removed`` beside it.

    Nothing is added when it worked: the three counts the report has always carried are what the API
    and the first UI read, and a shape that grows a key only when something went wrong is a signal a
    caller that checks the report at all cannot read as success.

    Counts only, never the name: this goes into the API response and the audit row."""
    after = _fingerprints_for(ws_dir, company_domain)
    failed = 1 if after is None else after
    if not failed:
        return {}
    removed = 0 if before is None or after is None else max(0, before - after)
    # the id and the counts; the person's name is what this log line must never carry
    log.error("workspace %s: an erasure removed %d of the company's layout fingerprint rows from %s and left %d "
              "behind; the rest of the erasure was applied", ws_id, removed, _ADAPTIVE_NAME, failed)
    return {"fingerprints_removed": removed, "fingerprints_failed": failed}


def _skipped(ws_id: str, what: str, exc: BaseException, failures: list[tuple[str, str]] | None) -> None:
    """One workspace left out of a walk: said at ERROR with its id and the error's TYPE — an
    exception's text can quote a stored value — and handed to a caller that has to report it."""
    log.error("workspace %s %s (%s); the other workspaces are not affected", ws_id, what, type(exc).__name__)
    if failures is not None:
        failures.append((ws_id, type(exc).__name__))


# ── workspaces ───────────────────────────────────────────────────────────────


class Workspaces:
    """Directories and one cached ``Store`` per workspace in use."""

    def __init__(self, base: Settings, hosting: Hosting, *, pepper: str | None = None,
                 is_globally_erased: Callable[[str], bool] | None = None,
                 on_erase: Callable[[str, str], None] | None = None,
                 previous_peppers: Sequence[str] = (),
                 globally_erased_among: Callable[[list[str]], set[str]] | None = None,
                 profiles: ControlPlane | None = None) -> None:
        """``pepper`` is the control plane's erasure pepper (derived from ``PHIUTO_SECRET`` when
        hosted). ``previous_peppers`` are the ones derived from the secrets before a rotation: only
        hashes are kept, so without them a rotated secret silently forgets every erasure.

        ``on_erase`` is called ``(hash, workspace_id)``. A ``Store`` reports the hash alone — it
        knows nothing of workspaces — so the id is bound here, per workspace: the global index
        suppresses a person for every tenant, and it must record which one asked
        (``ControlPlane.add_erasure_hash``). ``profiles`` is the control plane again, as where a hosted workspace's saved
        options are (``erase_saved_profile``)."""
        self.base, self.hosting = base, hosting
        self._profiles = profiles
        self._root = base.data_dir / "ws"
        self._pepper, self._is_globally_erased, self._on_erase = pepper, is_globally_erased, on_erase
        self._previous_peppers = tuple(previous_peppers)
        self._globally_erased_among = globally_erased_among
        self._stores: dict[str, Store] = {}
        self._lock = threading.RLock()
        # ids deleted with ``retire=True`` during this process: a request that resolved its session
        # just before the delete must not recreate the directory and write into it where no control
        # row, no listing and no API can reach it
        self._retired: set[str] = set()
        # workspace → erasures whose thread has not finished (erase_person): what the approve route asks,
        # so a review copy cannot be saved back while an erasure is rewriting the stored one
        self._erasing: Counter[str] = Counter()

    def _path(self, ws_id: str) -> Path:
        if ws_id == LOCAL:
            return self.base.data_dir        # so the existing var/phiuto.sqlite3 keeps working
        # the id becomes a path component: anything but twelve hex characters is refused, not cleaned
        if not isinstance(ws_id, str) or not _WORKSPACE_ID.fullmatch(ws_id) or ws_id in self._retired:
            raise ValueError("not a workspace id")
        return self._root / ws_id

    def _open(self, ws_id: str) -> Store:
        pepper, previous = self._pepper, self._previous_peppers
        if ws_id == LOCAL and not self.hosting.internet_facing:
            # Local mode has one workspace, and other openers of its file — `python -m phiuto run`,
            # anything that builds Store(settings.db_path) — know nothing of a control plane. The
            # pepper stays the one the file itself holds, so every opener computes the same hash and
            # an erasure filed through the server also holds for a run started from the terminal.
            pepper, previous = None, tuple(p for p in (*previous, self._pepper) if p)
        # The retired check, the directory and the database in ONE hold of the lock (ledger Ruling 26). Split,
        # a visitor's delete — retire, then purge — could land between them, and Store(), which makes its
        # parent directory, would bring a retired workspace back where no control row, link or sweep reaches it.
        with self._lock:
            return Store(self.dir_for(ws_id) / _DB_NAME, pepper=pepper, previous_peppers=previous,
                         is_globally_erased=self._is_globally_erased, on_erase=self._attributed_erase(ws_id),
                         keeps_memory=self.base.memory and not self.hosting.public,
                         globally_erased_among=self._globally_erased_among)

    def _attributed_erase(self, ws_id: str) -> Callable[[str], None] | None:
        """The one-argument callback a ``Store`` calls, carrying this workspace's id to the control
        plane: an entry in the shared index blanks results in every OTHER workspace, so it may not
        be anonymous (``ControlPlane.add_erasure_hash``)."""
        on_erase = self._on_erase
        return None if on_erase is None else (lambda h: on_erase(h, ws_id))

    def check_id(self, ws_id: str) -> None:
        """``ValueError`` unless ``ws_id`` names a workspace. Creates nothing."""
        self._path(ws_id)

    def unused_id(self) -> str:
        """A new workspace id for an anonymous scout: 48 random bits, and never one a directory — or an
        id retired in this process — already has, so a collision cannot hand one visitor another's
        workspace. Creates nothing."""
        with self._lock:
            for _ in range(5):
                ws_id = uuid.uuid4().hex[:12]
                if ws_id not in self._retired and not (self._root / ws_id).exists():
                    return ws_id
        raise RuntimeError("Could not allocate a workspace id.")

    def dir_for(self, ws_id: str) -> Path:
        with self._lock:        # against delete(): the check and the mkdir cannot straddle a removal
            path = self._path(ws_id)
            if ws_id != LOCAL:
                self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            return path

    def uploads_dir(self, ws_id: str) -> Path:
        path = self.dir_for(ws_id) / "uploads"
        path.mkdir(mode=0o700, exist_ok=True)
        return path

    def store_for(self, ws_id: str) -> Store:
        with self._lock:
            store = self._stores.get(ws_id)
            if store is None:
                store = self._stores[ws_id] = self._open(ws_id)
            return store

    def evict(self, ws_id: str) -> Store | None:
        """Forget a workspace's cached Store (public mode, once its one scout has ended) and hand it back,
        still OPEN: the caller closes it off the event loop (``Runs._close_off_loop``), because ``close()``
        folds the WAL back with a TRUNCATE checkpoint that waits — up to its busy timeout — on any reader
        holding a snapshot (ledger Ruling 26). The cache is for workspaces in use; a scout's is not once
        nothing writes to it, and kept, one Store per visitor — a descriptor, its WAL and its page cache —
        would pile up for the life of the process. The next ``store_for`` opens it again."""
        with self._lock:
            return self._stores.pop(ws_id, None)

    @contextmanager
    def reading(self, ws_id: str) -> Iterator[Store]:
        """One workspace on a PRIVATE connection, closed when the block ends — how the public routes
        read a scout. Not ``store_for``: a scout's cached Store is closed the moment its run ends
        (:meth:`evict`), which would pull it from under a stream still reading. ``ValueError`` for an id
        that names no workspace directory: a read never creates one.

        Opening runs the schema script and closing checkpoints the WAL, which waits while the run is
        writing: open and close off the event loop (a plain ``def`` route, or ``asyncio.to_thread``)."""
        with self._lock:        # against a removal between the check and the open
            if not self._path(ws_id).is_dir():
                raise ValueError("not a workspace id")
            store = self._open(ws_id)
        try:
            yield store
        finally:
            store.close()

    def all_ids(self) -> list[str]:
        """Every workspace on disk. ``local`` counts in local mode, and on an internet-facing server
        whenever an earlier local database is still there — retention and erasure must reach it too."""
        found = sorted(p.name for p in self._root.iterdir() if p.is_dir() and _WORKSPACE_ID.fullmatch(p.name)) \
            if self._root.is_dir() else []
        legacy = [LOCAL] if not self.hosting.internet_facing or self.base.db_path.is_file() else []
        return legacy + found

    def each_store(self, failures: list[tuple[str, str]] | None = None,
                   skip: frozenset[str] = frozenset()) -> Iterator[tuple[str, Store]]:
        """Walk every workspace on a private connection that is closed after use. The cache is for
        workspaces in use; a sweep over all of them must not hold a thousand files open, and must
        not close a connection a request is using.

        A workspace whose database cannot be opened is logged — its id and the error's type, never
        the error's text — and skipped, so one damaged file cannot stop the walk over the others. A
        caller that must say so (the operator CLI) passes ``failures`` and gets ``(id, type)`` pairs. ``skip`` names
        workspaces not to open at all (a backup leaves anonymous scouts' out)."""
        for ws_id in self.all_ids():
            if ws_id in skip:
                continue
            try:
                store = self._open(ws_id)
            except Exception as exc:  # noqa: BLE001 — isolation is the point: the next workspace still gets its turn
                _skipped(ws_id, "could not be opened", exc, failures)
                continue
            try:
                yield ws_id, store
            finally:
                store.close()

    def delete(self, ws_id: str, *, retire: bool = False) -> None:
        """Close the Store and remove everything the workspace holds. Stop its runs first
        (``Runs.stop_workspace``). A failure to remove is raised: a delete that silently leaves
        person data behind is worse than one that says it failed.

        ``retire=True`` (the server's account deletion) also refuses the id for the rest of this
        process's life — every later ``dir_for``/``store_for`` is a ``ValueError`` — so a request that
        was already past its session check cannot bring the directory back."""
        path = self._path(ws_id)
        with self._lock:
            if retire and ws_id != LOCAL:
                self._retired.add(ws_id)
            store = self._stores.pop(ws_id, None)
            if store:
                store.close()
            if ws_id != LOCAL:
                if path.is_dir():
                    shutil.rmtree(path)
                return
            # the local workspace IS the data dir, which also holds the control database and every
            # hosted workspace — only the workspace's own files go
            for name in _WORKSPACE_FILES:
                for suffix in ("", "-wal", "-shm"):
                    (path / (name + suffix)).unlink(missing_ok=True)
            if (path / "uploads").is_dir():
                shutil.rmtree(path / "uploads")

    def retire(self, ws_id: str) -> Store | None:
        """The first half of removing a workspace OFF the event loop (an anonymous scout's): refuse its
        id for the rest of this process and take its cached Store out of the cache, under the lock ``dir_for``
        takes, so from here no request can reopen the directory. The Store — cached only while a run writes
        through it, or an abandoned run might (``Runs._abandon``) — is handed back still OPEN, as :meth:`evict`
        hands it: the caller closes it off the event loop (``Runs._close_off_loop``), since ``close()`` waits
        on any reader's snapshot (ledger Ruling 26). :meth:`purge` is the second half. Idempotent: an id
        retired by a removal that failed half-way is retired again, and its directory can still go."""
        if ws_id == LOCAL or not isinstance(ws_id, str) or not _WORKSPACE_ID.fullmatch(ws_id):
            raise ValueError("not a workspace id")
        with self._lock:
            self._retired.add(ws_id)
            return self._stores.pop(ws_id, None)

    def purge(self, ws_id: str) -> None:
        """The second half: remove a RETIRED workspace's directory — in a worker thread, it can hold a
        day of cached pages. ``OSError`` when it cannot be removed, as :meth:`delete` raises it; the id
        stays retired, so nothing recreates the directory meanwhile, and calling this again finishes the
        job — which is why whatever points at the workspace (its control row) may only go once this has
        returned."""
        with self._lock:
            if ws_id not in self._retired:
                raise ValueError("retire a workspace before removing its directory")
        path = self._root / ws_id
        if path.is_dir():
            shutil.rmtree(path)

    async def erase_person(self, ws_id: str, name: str, company_domain: str) -> dict[str, int]:
        """How a route erases: off the event loop. The Store reads every cached page and every
        stored result that could hold the name; done on the loop, one tenant's request would stall
        every other tenant's. Returns counts only (``Store.erase_person_report``, plus the fingerprint
        counts below when there are any) — what the audit row may carry. The route still needs its
        own tight rate limit.

        The fingerprint store is checked, not believed. ``Store._forget_adaptive`` swallows every
        ``sqlite3.Error``, so a read-only, locked or damaged ``adaptive.sqlite3`` leaves the
        company's layout fingerprints in place while everything else is erased. The rows are counted
        before and after; when any survive, the report gains ``fingerprints_failed`` and
        ``fingerprints_removed`` (:func:`_fingerprint_note`), the ledger gains an entry and the log
        an ERROR — a client or a data subject must never be told an erasure finished when part of it
        did not.

        On a PRIVATE connection, closed afterwards, not the cached one: the cached Store's lock is
        what the event loop takes for the workspace's live run and its event stream, and the scan
        holds its connection's lock for seconds on a large cache. Under WAL the cached connection's
        readers go on meanwhile; a Store keeps nothing about erasures to itself (what runs that are
        going are handed is held per file, ``store._Since``), so both see the same the moment the
        scan commits it.

        While the thread runs, :meth:`erasing` is true for the workspace. It is set on the event loop
        before the thread is handed the work and cleared when that work is over. The work is shielded:
        a request that is cancelled (the client hung up) neither stops it half-way nor clears the flag
        while the rewrite is still going."""
        self._path(ws_id)                   # ValueError on anything that is not a workspace id, before a thread

        def erase() -> dict[str, int]:
            store = self._open(ws_id)
            try:
                ws_dir = store.path.parent
                before = _fingerprints_for(ws_dir, company_domain)
                # asked before and after: one that started meanwhile may have read what was not yet rewritten
                elsewhere = searched_elsewhere(store)
                report = store.erase_person_report(name, company_domain,
                                                   functools.partial(self.erase_saved_profile, ws_id, name))
                report.update(_fingerprint_note(ws_id, ws_dir, company_domain, before))
                elsewhere |= searched_elsewhere(store)
                if elsewhere:
                    report["searches_going"] = len(elsewhere)
                    try:
                        store.add_event(WORKSPACE_LEDGER, "erasure_incomplete", _SEARCHES_GOING,
                                        {"searches_going": len(elsewhere)})
                    except sqlite3.Error:
                        pass        # as below: the counts still go back
                if report.get("fingerprints_failed"):
                    try:
                        # in the ledger beside the erasure's own entry: the workspace's record of
                        # what was done is also the record of what was not
                        store.add_event(WORKSPACE_LEDGER, "erasure_incomplete", _FINGERPRINTS_LEFT,
                                        {"fingerprints_failed": report["fingerprints_failed"]})
                    except sqlite3.Error:
                        pass        # the ledger entry is the record, not the report: the counts still go back
                return report
            finally:
                store.close()

        def over(work: asyncio.Future[dict[str, int]]) -> None:
            with self._lock:
                self._erasing[ws_id] -= 1
                if self._erasing[ws_id] <= 0:
                    del self._erasing[ws_id]
            if not work.cancelled():
                work.exception()            # retrieved: a caller that hung up must not leave a warning behind

        with self._lock:
            self._erasing[ws_id] += 1
        work = asyncio.ensure_future(asyncio.to_thread(erase))
        work.add_done_callback(over)        # the task ends only once the thread has returned
        return await asyncio.shield(work)

    def erase_saved_profile(self, ws_id: str, name: str) -> int:
        """The options a workspace saved for its later runs name people too: an erasure reaches them by the rules it
        uses for a run's own (``store.without_named``). The local workspace's are in ``workspace.json``, the others' in
        the control plane. Returns how many profiles were rewritten."""
        if ws_id == LOCAL:
            from . import localprofile          # here: it reads ``LOCAL`` from this module as it is imported
            saved = localprofile.read(self.base)
            cleaned = without_named(saved["profile"], name)
            if cleaned == saved["profile"]:
                return 0
            localprofile.save(self.base, {**saved, "profile": cleaned})
            return 1
        workspace = self._profiles.get_workspace(ws_id) if self._profiles else None
        if workspace is None or (cleaned := without_named(workspace.profile, name)) == workspace.profile:
            return 0
        self._profiles.update_workspace(ws_id, profile=cleaned)
        return 1

    def erasing(self, ws_id: str) -> bool:
        """Whether an erasure started through :meth:`erase_person` is still rewriting this workspace."""
        with self._lock:
            return self._erasing.get(ws_id, 0) > 0

    def close_all(self) -> None:
        with self._lock:
            for store in self._stores.values():
                store.close()       # checkpoints the WAL, so the files on disk are whole
            self._stores.clear()


def open_tenancy(base: Settings, hosting: Hosting, *,
                 clock: Callable[[], datetime] | None = None) -> tuple[ControlPlane | None, Workspaces]:
    """The control plane and the workspaces, wired the one way that is right — for the server and
    for the operator CLI alike, so the two can never disagree about a pepper.

    Internet-facing (hosted or public): ``var/control.sqlite3`` (which refuses to open without
    ``PHIUTO_SECRET``), every Store on the erasure pepper that secret derives, the global erasure index
    asked and told — told which workspace asked, so an entry that suppresses a person everywhere can be
    traced and lifted — and the peppers of ``PHIUTO_SECRET_PREVIOUS`` still asked about. Public mode
    needs it for more than erasures: it holds which workspace each anonymous run id opens, and what
    each run cost. Local: no control plane at all — nothing signs in — and the one Store keeps the
    pepper its own file holds, so an existing ``var/phiuto.sqlite3`` and every erasure filed in it keep
    working."""
    if not hosting.internet_facing:
        return None, Workspaces(base, hosting)
    control = ControlPlane.for_hosting(base.data_dir / "control.sqlite3", hosting, clock=clock)
    return control, Workspaces(base, hosting, pepper=control.erasure_pepper(),
                               is_globally_erased=control.is_erased_hash, on_erase=control.add_erasure_hash,
                               previous_peppers=previous_erasure_peppers(hosting),
                               globally_erased_among=control.erased_among, profiles=control)


# ── removing an anonymous scout ──────────────────────────────────────────────

# Why a scout was removed, and who the audit row names for it (ledger Ruling 39; B1c REVISION 5): its owner through
# the delete token, the retention sweep, the operator's takedown, or the operator replaying a deletion a restore undid.
RemovalReason = Literal["owner", "retention", "takedown", "reapplied"]
_REMOVAL_ACTORS: dict[str, str] = {"owner": "visitor", "retention": "retention", "takedown": "operator",
                                   "reapplied": "operator"}


def finish_scout_removal(workspaces: Workspaces, control: ControlPlane, ws_id: str, run_id: str, *,
                         reason: RemovalReason) -> None:
    """The one way an anonymous scout's removal ends (architecture plan WP2) — the owner's delete and the retention
    sweep (``Runs``), the operator's ``admin delete-scout`` and ``admin reapply-deletions`` alike. The caller has
    RETIRED the workspace (``Workspaces.retire``: nothing can reopen it) and closed any Store it held; this blocks
    on disk and database, so the event loop calls it in a worker thread. In this order:

    1. the workspace directory (``Workspaces.purge``). ``OSError`` stops here: the handle row is how every later
       attempt finds the directory again, so it stays. A row that names no workspace id owns no directory of ours.
    2. the handle row — from here the share link answers exactly as a token never issued — AND the
       ``public_run.deleted`` audit row, ids only, whose actor is set by ``reason`` here and nowhere else: the record a
       restored backup is checked against. ONE transaction (``ControlPlane.remove_public_run``; audit, B1c review R1):
       a failure keeps the row and is raised (``sqlite3.Error``, ``ControlError``), so the next attempt — the owner's
       retry, the next sweep — finds the scout again; before, the row went and a failed record was swallowed.
    3. a ``scout_deleted`` line, ids only, on the scouts log (:data:`scout_log`) — outside control.sqlite3, so a
       restore of that database cannot roll it back too. The server's lines go to the container log; an ``admin``
       command's to that command's own output (the operator's terminal), which the operator keeps (B1d review M-1).

    The workspace's retired mark is in THIS process's memory only (audit R4): a failure after step 1 and a restart
    before the retry leave a row whose link opens a scout with no directory — read as gone — until the retry or the
    next sweep finishes the removal."""
    if _WORKSPACE_ID.fullmatch(ws_id):
        workspaces.purge(ws_id)
    control.remove_public_run(run_id, ws_id, actor=_REMOVAL_ACTORS[reason], reason=reason)
    scout_log.info("scout_deleted run=%s workspace=%s reason=%s", run_id,
                   ws_id if _WORKSPACE_ID.fullmatch(ws_id) else "-", reason)


# ── the supervisor ───────────────────────────────────────────────────────────


@dataclass
class _LiveRun:
    run_id: str
    ws_id: str
    store: Store
    engine: Engine
    task: asyncio.Task[None]
    # why it was told to stop, if it was. A run that is unwinding still holds its slot — and a
    # Chromium — so it stays in the books, and counts against the caps, until its task has ended.
    stopping: Literal["", "workspace", "shutdown", "parked", "watchdog"] = ""
    claim: int | None = None        # local mode: the flock that tells another process this run is alive
    # public mode, in memory only (Ruling 3): the visitor's keyed tag (Runs._visitor_tag), the budget reserved for
    # the run and the UTC day that reservation was counted against in the visitor's share (Runs._visitor_totals)
    visitor: str = ""
    reserved: float = 0.0
    day: str = ""
    watchdog: asyncio.TimerHandle | None = None      # public mode: cancels the run past its time (Ruling 19)
    # public mode, for its one line at the end (Runs._scout_finished): when it started (monotonic seconds), and what
    # its reservation settled at — None while it has not, and for good when nobody knows what it spent
    started: float = 0.0
    settled: float | None = None
    probe_token: float | None = None    # public mode: set when this scout is the breaker's one probe (llm.ProviderHealth)


def _row_cost(store: Store, run_id: str) -> float | None:
    """``result.total_cost_eur`` of a run's row — its last snapshot, a lower bound of what a run that
    was cut short spent — or ``None`` when there is none, or when the row cannot be read (its workspace is
    being removed under it): a cost nobody knows, which is never the same as 0."""
    try:
        run = store.get_run(run_id)
    except sqlite3.Error:
        return None
    result = (run or {}).get("result")
    cost = result.get("total_cost_eur") if isinstance(result, dict) else None
    return float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) else None


def _orphaned_deletion(done: asyncio.Future[bool]) -> None:
    """A visitor's deletion that ran on after its request was cancelled (``Runs.delete_public_run``): nobody awaits
    it any more, so its failure is logged here — by type only, like every exception in this module — and not left
    to asyncio's "never retrieved" traceback, which would print the exception's message."""
    failure = None if done.cancelled() else done.exception()
    if failure is not None:
        log.error("a scout's deletion failed after its request had gone (%s); its link still opens it, and a retry "
                  "finishes the job", type(failure).__name__)


def _ended_off_the_books(run_id: str, task: asyncio.Task[None]) -> None:
    """The end of a run the supervisor had already taken off the books (``Runs._off_the_books``: abandoned by the
    watchdog, or still unwinding when a shutdown gave up on it). Its done-callback, ``Runs._finished``, finds nothing
    left to do, so its exception is read here — and logged by type only, like every exception in this module: left
    unread, asyncio's "never retrieved" traceback prints its message, which can quote a page, a URL or a name."""
    failure = None if task.cancelled() else task.exception()
    if failure is not None:
        log.error("run %s ended after it was taken off the books (%s)", run_id, type(failure).__name__)


def _default_engine(settings: Settings, store: Store) -> Engine:
    from .engine import Engine   # imported here: the operator CLI walks workspaces without loading the pipeline
    return Engine(settings, store)


class Runs:
    def __init__(self, workspaces: Workspaces, base: Settings, hosting: Hosting, *,
                 engine_factory: EngineFactory | None = None,
                 clock: Callable[[], datetime] | None = None,
                 parked_limit_s: float | None = None,
                 control: ControlPlane | None = None) -> None:
        self.workspaces, self.base, self.hosting = workspaces, base, hosting
        # public mode: where each anonymous scout's handle and each run's reservation and cost are kept
        self._control = control
        self._engine_factory = engine_factory or _default_engine
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._live: dict[str, _LiveRun] = {}
        self._stopping: Counter[str] = Counter()     # workspaces being stopped or deleted right now
        self._closing = False
        self._pause_seen = False        # what _paused last found, so the operator's log hears each change once
        self._health_cache: dict[str, tuple[float, tuple[bool, AdmissionReason]]] = {}
        self._parked_limit_s = PARKED_LIMIT_S if parked_limit_s is None else max(0.0, parked_limit_s)
        # public mode, in memory only: each visitor's euros reserved or spent on the UTC day _visitor_day
        # (_visitor_totals), and the Stores of ended scouts still closing in a worker thread (_close_off_loop)
        self._visitor_day = ""
        self._spent_by_visitor: dict[str, float] = {}
        self._store_closes: dict[str, asyncio.Future[None]] = {}
        # the tasks of runs taken off the books before they ended (_off_the_books), until they end: _gate's bound
        self._off_books: set[asyncio.Task[None]] = set()
        # workspaces with a run whose end could not be written (a full disk): reconcile_lost closes it once it can be
        self._unwritten: set[str] = set()

    # ── starting ─────────────────────────────────────────────────────────────

    def start(self, principal_workspace_id: str, website: str, options: RunOptions, *,
              extras: dict[str, Any] | None = None) -> str:
        asyncio.get_running_loop()      # RuntimeError here, not a "queued" row with no task behind it
        ws_id = _workspace_id(principal_workspace_id)
        extras = _plain_json(extras or {})                       # refused before a row exists
        ws_dir = self.workspaces.dir_for(ws_id)                 # ValueError on anything that is not an id
        store = self.workspaces.store_for(ws_id)
        budget = self._budget_of(ws_dir, options)
        self._admit(ws_id, store, budget)
        # Hosted only: every local demo has the same ids ("local:local"), and one identifier shared by
        # every installation would tell the provider the opposite of the truth.
        user_id = getattr(principal_workspace_id, "user_id", None) or extras.get("user_id") or ""
        safety_id = safety_identifier(ws_id, str(user_id)) if self.hosting.hosted and user_id else ""
        return self._launch(ws_id, ws_dir, store, website, options, safety_id=safety_id, extras=extras,
                            then=lambda run_id: self._reserve_workspace(store, run_id, budget))

    def continue_run(self, principal_workspace_id: str, old_run_id: str, *, budget_eur: float | None = None,
                     max_minutes: float | None = None, review: bool = False, user_id: str = "",
                     saved_exclusions: Sequence[str] = ()) -> str:
        """A new run that takes up a stopped one (``continuation``): admitted, budgeted and recorded as any other run.
        What the seller excludes today holds for it: ``saved_exclusions``, their saved defaults, and the exclusions and
        customers lists held now. :class:`~phiuto.continuation.NotContinuable` says why a run is not taken up."""
        if self.hosting.public:
            raise continuation.NotContinuable("A public scout cannot be continued. Start a new one.")
        asyncio.get_running_loop()      # as start(): no row without a task behind it
        ws_id = _workspace_id(principal_workspace_id)
        ws_dir = self.workspaces.dir_for(ws_id)
        store = self.workspaces.store_for(ws_id)
        if old_run_id in self._live:    # its row may say cancelled while its last results are still being written
            raise continuation.NotContinuable("This run is still ending. Try again in a moment.")
        # an erasure in its thread rewrites the runs it listed when it began: a copy made now could slip past it. No
        # await separates this from the writes (as at the approve route)
        if self.workspaces.erasing(ws_id):
            raise continuation.NotContinuable("An erasure is being carried out. Try again in a moment.")
        run = store.get_run(old_run_id)
        continuation.check(store, run, now=self._clock())
        assert run is not None
        do_not_contact, customers, lists = continuation.lists_now(store)
        options = continuation.options_for(
            run, run_settings(self.base, self.hosting, ws_dir), ledger_eur=workspace_run_cost(store, old_run_id),
            budget_eur=budget_eur, max_minutes=max_minutes, review=review,
            excluded=[*saved_exclusions, *do_not_contact])
        budget = self._budget_of(ws_dir, options)
        self._admit(ws_id, store, budget)
        old = run.get("extras") or {}
        # the lists read now are among its documents: deleting one takes its names out of this run too
        read = list(dict.fromkeys([*lists, *(old.get("document_ids") or [])]))
        extras = _plain_json({"continues": old_run_id, "document_ids": read,
                              "strategy": old.get("strategy", "auto"), "refresh": False, "user_id": user_id,
                              "workspace_id": ws_id})
        safety_id = safety_identifier(ws_id, user_id) if self.hosting.hosted and user_id else ""

        def take_up(run_id: str) -> None:       # before the new run's first step
            self._reserve_workspace(store, run_id, budget)
            continuation.carry(store, old_run_id, run_id, customers)

        return self._launch(ws_id, ws_dir, store, run["website"], options, safety_id=safety_id, extras=extras,
                            then=take_up)

    def continuation_offer(self, ws_id: str, run: dict[str, Any],
                           saved_exclusions: Sequence[str] = ()) -> dict[str, Any] | None:
        """What a continuation of ``run`` would carry and get, for the run's page; ``None`` when there is none."""
        if self.hosting.public or run["id"] in self._live:
            return None
        ws_id = _workspace_id(ws_id)
        store = self.workspaces.store_for(ws_id)
        settings = run_settings(self.base, self.hosting, self.workspaces.dir_for(ws_id))
        return continuation.offer(store, run, settings, workspace_run_cost(store, run["id"]), saved_exclusions)

    def spend(self, ws_id: str) -> dict[str, float]:
        """What this workspace's runs have spent or hold reserved today and this month (UTC), and its ceilings
        (0 = none)."""
        store = self.workspaces.store_for(_workspace_id(ws_id))
        day, month = spend_window(store, self._clock())
        return {"day_eur": round(day, 4), "month_eur": round(month, 4), "day_ceiling_eur": self.base.day_eur,
                "month_ceiling_eur": self.base.month_eur}

    def hold_call(self, store: Store, call_id: str, eur: float) -> None:
        """Count ``eur`` against the workspace's day and month for a paid call made outside a run, as a run's budget is
        counted from its start: :class:`RunRefused` (``spend_ceiling``) when it no longer fits. The check and the row
        are one write, so two calls cannot both take the last of a ceiling, whichever process makes them; a process
        that dies leaves it held."""
        now = self._clock()
        with store.tx():
            if over_ceiling(store, eur, now, day_eur=self.base.day_eur, month_eur=self.base.month_eur):
                said = (f"This could cost up to €{eur:.2f}, which is more than what is left of this workspace's "
                        "spending ceiling. Try again tomorrow (UTC), or next month if the month's ceiling is used up.")
                raise RunRefused("spend_ceiling", said, decided_at=now)
            reserve_workspace_spend(store, call_id, eur, now)

    def settle_call(self, store: Store, call_id: str, cost_eur: float | None) -> None:
        """What a held call cost takes the place of what was held; a cost nobody knows leaves it whole. Never raises."""
        try:
            settle_workspace_spend(store, call_id, cost_eur)
        except sqlite3.Error as exc:
            log.error("a call's cost could not be settled — what was held stays counted: %s", type(exc).__name__)

    def _budget_of(self, ws_dir: Path, options: RunOptions) -> float:
        """The budget a run with these options is given: what its engine will read."""
        asked = clamp_options(options, self.hosting, self.base).budget_eur
        return run_settings(self.base, self.hosting, ws_dir).budget_eur if asked is None else asked

    def _reserve_workspace(self, store: Store, run_id: str, budget: float) -> None:
        # asked again in the write that takes it: another process (a terminal's standing run beside the server) may
        # have taken the last of a ceiling since :meth:`_admit` looked
        now = self._clock()
        with store.tx():
            over = over_ceiling(store, budget, now, day_eur=self.base.day_eur, month_eur=self.base.month_eur)
            if over:
                raise RunRefused("spend_ceiling", over, decided_at=now)
            reserve_workspace_spend(store, run_id, budget, now)

    def _launch(self, ws_id: str, ws_dir: Path, store: Store, website: str, options: RunOptions, *,
                safety_id: str, extras: dict[str, Any], then: Callable[[str], None] | None = None,
                visitor: str = "") -> str:
        """Build the engine and start its task: the one way :meth:`start` and :meth:`start_public` both
        start a run. ``then`` runs once the run is in the books, as the extras are written; either may
        fail, and the run is then cancelled before its first step and the error raised. ``visitor`` is a
        public scout's tag (:meth:`_visitor_tag`), on its books entry from the start for the visitor's caps."""
        engine = self._engine_factory(run_settings(self.base, self.hosting, ws_dir, safety_id=safety_id),
                                      store)
        run_id = engine.start(website, clamp_options(options, self.hosting, self.base))
        # From here a task exists. It goes into the books BEFORE anything that can fail, so whatever
        # happens next it is counted against the caps, can be cancelled, and is stopped at shutdown.
        task = engine.handles[run_id].task
        assert task is not None
        # claimed before the task takes its first step, so a server booting beside this one (or a terminal
        # run's) never closes it as interrupted, and an erasure made by another process sees it going
        claim = claim_run(ws_dir, run_id)
        self._live[run_id] = _LiveRun(run_id, ws_id, store, engine, task, claim=claim, visitor=visitor)
        task.add_done_callback(lambda done, run_id=run_id: self._finished(run_id, done))
        try:
            # the task has not run yet — start() is synchronous — so the extras are on the row
            # before the first stage can read them
            store.set_run_extras(run_id, extras)
            if then is not None:
                then(run_id)
        except BaseException:
            # a locked database, a full disk: the caller gets the error and no run is left behind it
            if not engine.cancel(run_id):
                task.cancel()
            raise
        return run_id

    def start_public(self, website: str, *, client_ip: str, market: Sequence[str] = (), brief: str = "",
                     personas: Sequence[str] = (), signals: Sequence[str] = (),
                     company: CompanyInputs | None = None) -> PublicScout:
        """An anonymous scout (public mode): a workspace of its own, minted here, and a share token for it —
        whose SHA-256 the control plane keeps against the run — as the only way back to it, with a separate
        delete token (ledger Ruling 16 REVISED). The engine's run id stays internal.

        The run's options are built HERE (ledger Ruling 12): what a visitor said reaches them only through these
        parameters. ``brief`` and ``personas`` are the short offer and role titles the route checked, normalised and
        capped here. ``market`` — where the visitor said to look (C1) — becomes the run's geographies only as
        canonical names of ``geo.MARKETS`` (at most ``geo.MAX_MARKETS``, duplicates merged, :func:`_market_places`).
        ``company`` is bare domains to leave out, codes of closed lists that become sentences written in code, a size
        band, and a lead count that is never above the operator's (:class:`~phiuto.scoutbrief.CompanyInputs`). The
        route has already refused anything else in words; ``market`` and ``company`` are checked again here, first,
        so a caller that skipped that check cannot put a visitor's text in a prompt. An empty one is the scout of
        before: the model reads where the site sells. Otherwise the default envelope, with no review pause (no public route could approve it, and it would hold a run slot until it timed out) and
        no thorough search, sized by the operator's settings under the service's ceilings. No documents; the
        playbook in ``auto`` mode (ledger Ruling 59), which ``strategy.choose_mode`` bounds by the budget. That
        extra is the service's own ask: a run with no extras at all is understand.py's mode "off" (the CLI's,
        the golden run's), and a scout started so never ran the playbook.

        Every refusal (:meth:`_admit_public`) is decided before anything exists — no directory, no handle,
        no reservation. Once admitted, the run's whole budget is reserved against the day and against the
        visitor's share before its task takes a step, its watchdog is armed, and the workspace, the run row,
        the handle and the reservation all exist when this returns: a client reads the run at once, and a
        404 then would read as "gone".

        ``client_ip`` becomes the visitor's tag (:meth:`_visitor_tag`) — the run's ``safety_identifier`` and
        the key of the visitor's caps, in memory only — and nothing else: it is not stored. A start that
        fails once the workspace exists removes it and releases its reservation (:meth:`_discard`)."""
        asyncio.get_running_loop()      # RuntimeError here, not a "queued" row with no task behind it
        geographies = _market_places(market)
        narrowing = (company or CompanyInputs()).checked()     # as the market: ValueError before anything exists
        count = None if narrowing.n_leads is None else min(narrowing.n_leads, self.base.default_n_leads)
        public_personas = list(dict.fromkeys(" ".join(value.split()) for value in personas if value.strip()))[:5]
        public_signals = list(dict.fromkeys(str(value) for value in signals if str(value).strip()))[:5]
        # the brief is capped at 500 characters, and it is the OFFER that gives way: the signals are what the visitor
        # ticked, a closed list of short words, and a cap applied after they were appended cut them off mid-word
        signal_line = f" Signals: {', '.join(public_signals)}" if public_signals else ""
        public_brief = (" ".join(brief.split())[:max(0, 500 - len(signal_line))].rstrip() + signal_line).strip()
        control = self._public_control()
        visitor, budget = self._visitor_tag(client_ip), _run_budget(self.base, self.hosting)
        probe = self._admit_public(visitor, budget)
        try:
            ws_id = self.workspaces.unused_id()
        except BaseException:
            PROVIDER_HEALTH.release_probe(probe)     # the breaker's one probe slot must not stay held for PROBE_TIMEOUT_S
            raise
        reserved: list[str] = []
        handle: list[tuple[str, str]] = []

        def record(run_id: str) -> None:
            # the reservation first, so the day counts the run from the moment a link can open it. Only a row
            # THIS start wrote is its to release: a (48-bit) run-id collision fails on the handle's key below.
            if control.reserve_spend(run_id, budget):
                reserved.append(run_id)
            handle.append(control.add_public_run(run_id, ws_id))

        try:
            ws_dir = self.workspaces.dir_for(ws_id)
            store = self.workspaces.store_for(ws_id)
            # per visitor, not per scout (Ruling 27): the workspace is new for every scout, and hashed in,
            # it would make each scout a stranger the provider could never link to the visitor's others
            run_id = self._launch(ws_id, ws_dir, store, website,
                                  RunOptions(
                                      review=False, thorough=False, geographies=geographies,
                                      brief=public_brief, persona_titles=public_personas,
                                      exclusions=list(narrowing.exclude), disqualifiers=narrowing.disqualifiers(),
                                      size_band=narrowing.size_band, n_leads=count),
                                  safety_id=safety_identifier("public", visitor), extras={"strategy": "auto"},
                                  then=record, visitor=visitor)
        except BaseException:
            PROVIDER_HEALTH.release_probe(probe)         # it never started: the next visitor may be the probe
            self._discard(ws_id, reserved)
            raise
        live = self._live[run_id]
        live.probe_token = probe
        totals = self._visitor_totals()
        totals[visitor] = totals.get(visitor, 0.0) + budget
        live.reserved, live.day, live.started = budget, self._visitor_day, time.monotonic()
        self._arm_watchdog(live)
        scout_log.info("scout_started run=%s reserved_eur=%.2f", run_id, budget)
        token, delete_token = handle[0]
        return PublicScout(token=token, delete_token=delete_token, run_id=run_id)

    def public_lookup(self, token: str) -> tuple[str, str] | None:
        """``(ws_id, run_id)`` of the scout a share token opens, or ``None`` — the ONE way a public route
        resolves a handle (ledger Ruling 16 REVISED). Malformed, unknown, a prefix, deleted: all ``None``
        alike, so the route answers every one of them with the same 404. So is a scout past its retention
        (``Hosting.anon_retention_days``, on this class's clock), at read time (B2 review access-3): the sweep that
        removes it runs daily, and until it has, the link opened a scout the privacy notice says is gone. A
        control-plane read and nothing else, so — unlike the rest of this class — it may be called from a worker
        thread."""
        horizon = self._clock().astimezone(timezone.utc) - timedelta(days=self.hosting.anon_retention_days)
        found = self._public_control().public_run(token, started_since=horizon.isoformat(timespec="seconds"))
        return (found[1], found[0]) if found is not None else None

    # A scout's booking pages (K1, ledger Ruling 77): control-plane reads and writes only, so — like public_lookup —
    # these may be called from a worker thread. The pages' own rows are in the scout's workspace (publicplane).
    def public_owner(self, token: str, delete_token: str) -> bool:
        """Whether ``delete_token`` is the one minted with this share token: the owner's capability (Ruling 16
        REVISED), which setting, revoking and verifying the scout's booking link need as deleting it does."""
        return self._public_control().public_delete_allowed(token, delete_token)

    def booking_lookup(self, token: str) -> tuple[str, str, str, str, str] | None:
        """``(ws_id, run_id, lead_id, expires_at, scout_key)`` of the booking page a page token opens, or ``None`` for
        every token that opens none — never issued, revoked, or its scout gone or past its retention (the horizon
        :meth:`public_lookup` reads). One rule, at read time: a page lives exactly as long as its scout — it closes,
        and ``expires_at`` says so, when the scout does, by the retention in force NOW (K1f; K1 review M-6: an end fixed
        when the page was minted closed it early after the operator raised the retention). ``scout_key``: what the
        scout's own allowances are keyed by — its share token's SHA-256, as ``api.deps.scout_key`` makes it (K1g M2)."""
        horizon = self._clock().astimezone(timezone.utc) - timedelta(days=self.hosting.anon_retention_days)
        found = self._public_control().booking_page(token, started_since=horizon.isoformat(timespec="seconds"))
        if found is None:
            return None
        ws_id, run_id, lead_id, started, scout_key = found
        return ws_id, run_id, lead_id, self._scout_ends(started), scout_key

    def issue_booking_tokens(self, run_id: str, ws_id: str, tokens: Mapping[str, str]) -> str | None:
        """Keep a scout's booking pages — lead id → page token — for as long as the scout, and answer when that is by
        today's retention; ``None``, and nothing kept, when the scout has no row any more (removed meanwhile)."""
        control = self._public_control()
        started = control.public_run_started(run_id)
        if started is None:
            return None
        control.add_booking_tokens(run_id, ws_id, tokens)
        return self._scout_ends(started)

    def _scout_ends(self, started: str) -> str:
        """When a scout started at ``started`` ends: ``Hosting.anon_retention_days`` later (UTC, whole seconds)."""
        ends = datetime.fromisoformat(started) + timedelta(days=self.hosting.anon_retention_days)
        return ends.astimezone(timezone.utc).isoformat(timespec="seconds")

    def revoke_booking_tokens(self, run_id: str) -> int:
        """Every booking page's token of a scout — deleted after the pages' workspace rows, which already stopped them
        opening (``publicplane.LocalPublicPlane.revoke_booking``, K1g LOW a)."""
        return self._public_control().delete_booking_tokens(run_id)

    def _public_control(self) -> ControlPlane:
        if not self.hosting.public or self._control is None:
            raise RuntimeError("An anonymous scout needs PHIUTO_MODE=public and the control plane that keeps "
                               "its handle.")
        return self._control

    def _visitor_tag(self, client_ip: str) -> str:
        """Who a public run's visitor is, as far as anything here knows (ledger Rulings 4, 17 and 27):
        ``anon-`` and 16 hex characters of HMAC-SHA256(PHIUTO_SECRET, the address's rate-limit bucket — its
        /64 for IPv6). It is hashed into the ``safety_identifier`` with nothing that changes per scout, so
        OpenAI's abuse handling can act on that visitor rather than on the operator's key, and it keys the
        visitor's own caps — one live scout, a share of the day. Keyed by the secret, so nobody can recover
        the address by hashing the address space; held in memory only (the run's ``Settings`` and
        :class:`_LiveRun`), never stored (Ruling 3)."""
        from .auth import ip_bucket     # here: auth hashes a password at import, which the operator CLI need not pay
        digest = hmac.new(self.hosting.secret.encode(), ip_bucket(client_ip).encode(), hashlib.sha256).hexdigest()
        return f"anon-{digest[:16]}"

    def _discard(self, ws_id: str, reserved: Sequence[str] = ()) -> None:
        """Remove the workspace of a public start that failed, and release what it reserved. Nothing has run in
        it: a task that exists was cancelled before its first step — it spent nothing, so its reservation
        settles at 0 — and its own settling reads a closed store as nothing to do. Retired: the retention
        sweep's thread may have listed the directory a moment ago, and would otherwise recreate it — an empty
        workspace no control row points to. The id was never handed out, so retiring it costs nothing."""
        try:
            self.workspaces.delete(ws_id, retire=True)
        except (OSError, ValueError) as exc:
            log.error("workspace %s could not be removed after its scout failed to start (%s)", ws_id,
                      type(exc).__name__)
        for run_id in reserved:
            self._settle_row(run_id, 0.0)

    def _visitor_totals(self) -> dict[str, float]:
        """Each visitor's euros reserved or spent TODAY (UTC), by tag — in memory only (Ruling 3), so it starts
        again from nothing when the UTC day changes and on every restart: a restart errs towards letting a
        visitor back in, while the day's own ceiling, kept in the control plane, still holds."""
        today = self._clock().astimezone(timezone.utc).date().isoformat()
        if today != self._visitor_day:
            self._visitor_day, self._spent_by_visitor = today, {}
        return self._spent_by_visitor

    def _paused(self) -> bool:
        """The operator's pause (security plan C1-02): a file named :data:`PAUSE_FILE` at the top of the data directory.
        While it exists no new scout is admitted, with no restart and without touching the scouts already running — the
        lever for an abuse run at 3 am (`docker compose exec app touch /data/PAUSED`; `rm` to resume). Read on every
        admission, one stat of a path the operator owns; an unreadable directory is not a pause (the storage gate
        already refuses a volume that cannot be read). Public mode only: a local demo has no one to refuse.

        Each change is one WARNING in the operator's log, when an admission or a health check first sees it: the pause
        is otherwise silent, and a file left behind after the 3 am incident would refuse every visitor unnoticed."""
        if not self.hosting.public:
            return False
        try:
            paused = (self.base.data_dir / PAUSE_FILE).exists()
        except OSError:                          # Path.exists() re-raises EACCES: that must not turn admission (and the
            paused = False                       # health route behind it) into a 500
        if paused != self._pause_seen:
            self._pause_seen = paused
            log.warning("the pause file %s %s", PAUSE_FILE, "now refuses every new scout" if paused
                        else "is gone: new scouts are admitted again")
        return paused

    def _gate(self, visitor: str | None, budget: float) -> AdmissionReason:
        """Why a new scout of ``budget`` would be refused right now, or ``"ok"`` — the ONE computation behind
        :meth:`_admit_public`, :meth:`admission_state` and :meth:`admission_state_for`, so the health route
        cannot promise a start the admission then refuses. ``visitor`` (a tag) adds that visitor's two caps;
        ``None`` is the service's own answer, which is nobody's in particular.

        In the order a refusal is given (Ruling 17 REVISED): a restart; the visitor's live scout — one at a
        time, counted while it is in the books and its row has not ended (:meth:`_holds_visitor`); the day —
        today's spend, in which every scout is reserved at its whole budget until its cost settles it, plus this
        scout's budget must not pass ``max_daily_spend_eur``, so the day never commits beyond its ceiling;
        the visitor's share of the day, counted the same way in memory; what is stored (:meth:`_storage_full`); the
        global run slots, which a run holds until its task has ended — and behind them :data:`TASKS_PER_SLOT`, which
        also counts the tasks of abandoned scouts that have not ended."""
        h = self.hosting
        if self._closing or self._paused() or (h.public and PROVIDER_HEALTH.down()):
            return "closing"
        if visitor is not None and \
                sum(self._holds_visitor(live, visitor) for live in self._live.values()) >= h.runs_per_visitor_live:
            return "visitor_busy"
        if h.public and self._control is not None:
            if self._control.spend_today() + budget > h.max_daily_spend_eur:
                return "daily_cap"
            if visitor is not None and \
                    self._visitor_totals().get(visitor, 0.0) + budget > h.max_visitor_share * h.max_daily_spend_eur:
                return "visitor_share"
            if self._storage_full(self._control):
                return "storage"
        active = self.active()
        if active >= h.max_runs_global or active + len(self._off_books) >= TASKS_PER_SLOT * h.max_runs_global:
            return "concurrency"
        return "ok"

    def _storage_full(self, control: ControlPlane) -> bool:
        """Public mode: no room for another scout (audit, B1c review R9) — ``Hosting.max_stored_scouts`` are kept
        already, or the data volume has less than ``Hosting.min_free_disk_mb`` free. Nothing else bounds how many are
        kept: a scout that settles cheap costs the day little, and each one is disk and a share of every sweep. Room
        comes back as retention deletes them; a volume that cannot be read counts as full — refusing errs safe."""
        h = self.hosting
        if control.public_runs_stored()[0] >= h.max_stored_scouts:
            return True
        try:
            free = shutil.disk_usage(self.base.data_dir).free
        except OSError:
            return True
        return free < h.min_free_disk_mb * 1024 * 1024

    def _holds_visitor(self, live: _LiveRun, visitor: str) -> bool:
        """Whether ``live`` is ``visitor``'s live scout for the one-at-a-time cap: theirs, and its row not yet
        ended. The engine writes ``done`` before its teardown closes the gateway and the provider client, and a
        visitor who presses "scout again" on that event must not be told they already have one running; the
        global slot stays taken until the task has ended (:meth:`active`). A row that cannot be read counts as
        live — the cap errs towards refusing."""
        if live.visitor != visitor:
            return False
        try:
            row = live.store.get_run(live.run_id)
        except sqlite3.Error:
            return True
        return row is None or row["status"] not in TERMINAL

    def _misconfigured(self, budget: float) -> bool:
        """Public mode: no FRESH visitor could ever be admitted — a visitor's share of the day, or the day itself,
        is smaller than one scout's budget (a €10 day at the 0.25 default is €2.50 a visitor, under a €4 scout).
        The service-wide answer has no visitor to ask the share of, so without this ``/api/health`` said
        "accepting" while every start was refused ``visitor_share``. (Ledger Ruling 49 also has the boot gates
        refuse such a configuration; this answer holds whatever boots.)"""
        h = self.hosting
        return h.public and (h.max_daily_spend_eur < budget or h.max_visitor_share * h.max_daily_spend_eur < budget)

    def admission_state(self) -> tuple[bool, AdmissionReason]:
        """``(accepting, reason)`` — whether a new scout would be admitted now and, if not, why, in one
        word. For ``/api/health``: never a euro figure, because the client sees counts, never euros. Asked for
        a fresh visitor, so ``misconfigured`` comes first (:meth:`_misconfigured`); a start refused on such a
        configuration refuses in its own words (``visitor_share`` or ``budget_paused``).
        Loop-affine like the rest of this class: call it from an ``async`` route, not a worker thread."""
        budget = _run_budget(self.base, self.hosting)
        reason: AdmissionReason = "misconfigured" if self._misconfigured(budget) else self._gate(None, budget)
        return reason == "ok", reason

    # How long the anonymous health route may repeat an answer (security plan pub-04). The answer reads the day's spend
    # and the stored-scout count under the control plane's lock, and the route runs on the event loop every visitor shares:
    # a flood of health checks, or a worker thread holding that lock through a slow write, would otherwise be paid for by
    # everyone. A START never uses this cache — :meth:`_admit_public` asks :meth:`_gate` itself — so a stale "ok" costs a
    # visitor one refused click at worst, never a scout past a cap.
    HEALTH_CACHE_S = 1.0

    def admission_state_for(self, client_ip: str) -> tuple[bool, AdmissionReason]:
        """The same for one visitor: :meth:`admission_state` plus ``visitor_busy`` and ``visitor_share``, the
        two caps that are theirs alone. Loop-affine, like :meth:`admission_state`. Repeated for the same visitor within
        :data:`HEALTH_CACHE_S`, so the health route is cheap to hammer."""
        tag = self._visitor_tag(client_ip)
        now = time.monotonic()
        cached = self._health_cache.get(tag)
        if cached is not None and now - cached[0] < self.HEALTH_CACHE_S:
            return cached[1]
        budget = _run_budget(self.base, self.hosting)
        reason: AdmissionReason = "misconfigured" if self._misconfigured(budget) else self._gate(tag, budget)
        answer = (reason == "ok", reason)
        if len(self._health_cache) >= 2048:                  # bounded: a stranger chooses the key
            self._health_cache.clear()
        self._health_cache[tag] = (now, answer)
        return answer

    def _admit_public(self, visitor: str, budget: float) -> float | None:
        """Refuse a public start before anything of it exists, for the reason :meth:`_gate` gives. Every scout
        is a fresh workspace, so a per-workspace cap or daily allowance would cap nothing: the caps are the
        service's and the visitor's; the per-address start limits are the routes'."""
        if not self.base.has_key and not self.base.offline:
            raise RunRefused("no_key", _NO_KEY)
        gate = self._gate(visitor, budget)
        refusal = _PUBLIC_REFUSALS.get(gate)
        before = PROVIDER_HEALTH.probe_at
        if refusal is None and not PROVIDER_HEALTH.claim_probe():
            refusal = _PUBLIC_REFUSALS["closing"]      # after a cool-down ONE scout finds out whether the account answers
        if refusal is not None:
            # the day was judged on this clock (the control plane's, Runs'): its midnight is the Retry-After's
            raise RunRefused(*refusal, decided_at=self._clock())
        # the stamp of the probe THIS scout became (None for any other): given back if it ends without the provider answering
        return PROVIDER_HEALTH.probe_at if PROVIDER_HEALTH.probe_at != before else None

    def _arm_watchdog(self, live: _LiveRun) -> None:
        """Ruling 19: cancel a public scout ``watchdog_grace_s`` past its own wall clock, even when a stuck await
        never hands control back to the engine's own checks. Disarmed when the run ends (:meth:`_finished`)."""
        delay = _run_minutes(self.base, self.hosting) * 60.0 + self.hosting.watchdog_grace_s
        if not math.isfinite(delay):
            # PHIUTO_MAX_MINUTES=nan reaches here as nan: a timer the loop cannot order, which would never fire
            delay = self.hosting.max_minutes * 60.0 + self.hosting.watchdog_grace_s
        live.watchdog = asyncio.get_running_loop().call_later(delay, self._watchdog, live.run_id)

    def _watchdog(self, run_id: str) -> None:
        """The watchdog firing on a scout that is still live: said on its own ledger, then cancelled — through
        the engine, else the task itself — and marked ``stopping`` so the caps count it until it has unwound.
        One cancel is not enough on its own: it can land in an await that swallows it, and the engine's
        ``finally`` then awaits the closes of its gateway, provider client and sources, any of which can hang
        (a Chromium that will not close). So a second timer stands behind it (:meth:`_abandon`); whichever timer
        is armed, :meth:`_finished` disarms it."""
        live = self._live.get(run_id)
        if live is None or live.task.done():
            return
        if not live.stopping:
            live.stopping = "watchdog"
            try:
                live.store.add_event(run_id, "warn", _OVERTIME, {"reason": "time_limit"})
            except sqlite3.Error:
                pass                    # the ledger line is the courtesy; the cancel below is the point
        if not live.engine.cancel(run_id):
            live.task.cancel()
        live.watchdog = asyncio.get_running_loop().call_later(self.hosting.watchdog_abandon_s, self._abandon, run_id)

    def _abandon(self, run_id: str) -> None:
        """``watchdog_abandon_s`` after the watchdog's cancel the task has still not ended: its teardown is hung.
        Its row is closed if it is still open — the cancel may have been swallowed before the engine's own handler
        could close it, and the scout's page would show it live until the next boot — then the task is cancelled
        once more and taken off the books (:meth:`_off_the_books`): its global slot and its visitor are free again
        (its task still counts towards :data:`TASKS_PER_SLOT` until it ends), while its reservation stays whole and
        unsettled — nobody knows what it spent, and an unknown cost is never counted as less than the budget. Its
        cached Store is left open, since the task may still write; a removal of the workspace closes it off the loop
        (:meth:`_retire_public`). If the task ever ends, nothing is settled and its error is logged by type
        (:func:`_ended_off_the_books`). One ERROR line, by the run's id."""
        live = self._live.get(run_id)
        if live is None or live.task.done():
            return
        live.watchdog = None
        self._close_row(live)
        live.task.cancel()
        self._off_the_books(live)
        log.error("run %s: abandoned — its task did not end %.0f s after the watchdog cancelled it; its slot is "
                  "free and today counts its whole budget", run_id, self.hosting.watchdog_abandon_s)

    def _admit(self, ws_id: str, store: Store, budget: float) -> None:
        h = self.hosting
        if not self.base.has_key and not self.base.offline:
            raise RunRefused("no_key", _NO_KEY)
        if self._closing:
            raise RunRefused("at_capacity", _RESTARTING)
        if self._stopping[ws_id]:
            # its runs are being stopped, usually because it is being deleted: a run admitted now
            # would write into a directory that is about to go
            raise RunRefused("workspace_busy", "This workspace's runs are being stopped. Try again in a minute.")
        if self.active(ws_id) >= h.max_runs_per_workspace:
            raise RunRefused("workspace_busy", "A run is already in progress in this workspace. Wait for it to "
                                               "finish, or cancel it, then start again.")
        if self.active() >= h.max_runs_global:
            if h.hosted and self._release_parked(ws_id):
                # the slot frees when that run's task has unwound, which is not now: this request is
                # still refused, and the next one — Retry-After — gets the slot
                raise RunRefused("at_capacity", "The service is at capacity — every run slot is in use. One is being "
                                                "freed now; try again in a minute.")
            raise RunRefused("at_capacity", _NO_SLOT)
        # a daily allowance protects a shared service from one tenant; on your own machine there is
        # nobody to protect, and local mode cannot configure it
        if h.hosted:
            since = (self._clock() - timedelta(hours=24)).isoformat(timespec="seconds")
            if store.count_runs_since(since) >= h.runs_per_day:
                raise RunRefused("daily_limit", f"This workspace has started {h.runs_per_day} runs in the last "
                                                "24 hours, which is the limit. Try again later.")
        # the ceilings that are larger than one run, on top of every cap above: the run's whole budget must still fit
        over = over_ceiling(store, budget, self._clock(), day_eur=self.base.day_eur, month_eur=self.base.month_eur)
        if over:
            raise RunRefused("spend_ceiling", over, decided_at=self._clock())

    def _release_parked(self, requester: str) -> bool:
        """Hosted and at capacity: the run of ANOTHER workspace that has waited longest at a review
        pause — longer than ``parked_limit_s`` — gives its slot up. Its client is told so on the run's
        own ledger, what it had read is kept, and the engine closes it as ``cancelled``. This happens
        only while someone is waiting for a slot: on a quiet service a client reading their playbook
        is never cut off. ``True`` when a slot is being freed (by this call or an earlier one)."""
        if any(live.stopping == "parked" and not live.task.done() for live in self._live.values()):
            return True                  # one is already unwinding for a waiting client; do not take a second
        now, oldest = self._clock(), None
        for live in self._live.values():
            if live.ws_id == requester or live.stopping or live.task.done():
                continue
            try:
                row = live.store.get_run(live.run_id)
                parked = row is not None and row["status"] == "awaiting_user"
                since = datetime.fromisoformat(str(row["updated_at"])) if parked else None
            except (sqlite3.Error, TypeError, ValueError):
                continue
            if since is None or (now - since).total_seconds() < self._parked_limit_s:
                continue
            if oldest is None or since < oldest[0]:
                oldest = (since, live)
        if oldest is None:
            return False
        live = oldest[1]
        minutes = max(1, round(self._parked_limit_s / 60))
        try:
            live.store.add_event(live.run_id, "info", f"This run waited at its review for more than {minutes} minute"
                                 f"{'s' if minutes != 1 else ''} while other clients were waiting for a run slot, so "
                                 "Phiuto stopped it to free the slot. Everything it had read is kept. Start it again "
                                 "when you have time to review.", {"reason": "parked_limit"})
        except sqlite3.Error:
            pass
        live.stopping = "parked"
        if not live.engine.cancel(live.run_id):
            live.task.cancel()
        return True

    # ── a run in flight ──────────────────────────────────────────────────────

    def _scoped(self, ws_id: str, run_id: str) -> _LiveRun | None:
        live = self._live.get(run_id)
        return live if live and live.ws_id == ws_id and not live.task.done() else None

    def parked_stage(self, ws_id: str, run_id: str) -> str | None:
        """The review pause a live run of this workspace is waiting at right now, or ``None``. An
        approval has to answer THAT pause: a stale second tab that approves ``model`` after the run
        has moved on to ``plan`` must save nothing, not rewrite the playbook of a search in flight."""
        live = self._scoped(ws_id, run_id)
        handle = live.engine.handles.get(run_id) if live else None
        for stage, waiting in (getattr(handle, "approvals", None) or {}).items():
            if not waiting.done():
                return str(stage)
        return None

    def _bounded(self, edits: dict[str, Any]) -> dict[str, Any]:
        """The engine applies ``edits["options"]`` with ``model_copy(update=…)``, which validates
        nothing — so an approval would otherwise be a way around every clamp ``start`` applied."""
        patch = edits.get("options")
        if not patch:
            return edits
        try:
            parsed = RunOptions.model_validate(patch)
        except ValidationError as exc:
            fields = ", ".join(sorted({".".join(str(part) for part in err["loc"]) for err in exc.errors()}))
            raise ValueError(f"These run options are not valid: {fields}.") from None   # never echo the input
        clamped = clamp_options(parsed, self.hosting, self.base)
        return {**edits, "options": {name: getattr(clamped, name) for name in parsed.model_fields_set}}

    def bounded_edits(self, edits: dict[str, Any]) -> dict[str, Any]:
        """Validate and clamp an approval's edits WITHOUT releasing anything — so a caller can refuse
        (``ValueError``, field names only) before it saves anything the approval carries."""
        return self._bounded(edits)

    def approve(self, ws_id: str, run_id: str, stage: str, edits: dict[str, Any]) -> bool:
        live = self._scoped(ws_id, run_id)
        return live.engine.approve(run_id, stage, self._bounded(edits)) if live else False

    def cancel(self, ws_id: str, run_id: str) -> bool:
        live = self._scoped(ws_id, run_id)
        if live:
            return live.engine.cancel(run_id)
        store = self.workspaces.store_for(_workspace_id(ws_id))
        return run_id in store.active_run_ids() and self._close_lost(store, run_id)

    def live_run_ids(self, ws_id: str | None = None) -> list[str]:
        return [r.run_id for r in self._live.values() if not r.task.done() and ws_id in (None, r.ws_id)]

    def active(self, ws_id: str | None = None) -> int:
        return len(self.live_run_ids(ws_id))

    def is_live(self, ws_id: str, run_id: str) -> bool:
        """Whether a stream reading this run should keep reading (ledger Ruling 32): the run is in the books — its
        task has not ended, so it may still write — or its workspace is being stopped or deleted right now, in which
        case what the stream says at its end is decided once that is over (a deleted scout's stream ends "gone",
        not "cancelled" half-way through its own deletion). From memory, not a SQLite query every half second."""
        return run_id in self._live or self._stopping[ws_id] > 0

    async def wait(self, run_id: str) -> None:
        """Returns when the run has ended (at once if it is not live). Never raises the run's error."""
        live = self._live.get(run_id)
        if live:
            await asyncio.wait([live.task])

    # ── ending ───────────────────────────────────────────────────────────────

    def _finished(self, run_id: str, task: asyncio.Task[None]) -> None:
        """Drop the engine, its handle, its page cache and the key they hold. Nothing else refers
        to them, so this is where a finished run's memory goes."""
        live = self._live.pop(run_id, None)
        if live is None:
            return                   # already taken off the books (this is idempotent)
        PROVIDER_HEALTH.release_probe(live.probe_token)    # a probe that ended without the provider answering is not still out
        if live.watchdog is not None:
            live.watchdog.cancel()
        self._settle_spend(live)     # before the handle goes: the run's meter is on it
        live.engine.handles.pop(run_id, None)
        try:
            if live.stopping == "shutdown":
                self._interrupt(live)    # "cancelled" would be a lie: nobody cancelled it, the server went away
            else:
                self._settle(live, task)
        finally:
            self._release_claim(live)    # after the row is final: from here a reconcile may close it
            if self.hosting.public:
                self._scout_finished(live)
                # a scout's workspace holds its one run, and nothing writes there once it has ended: the
                # public routes read it on a private connection (Workspaces.reading)
                store = self.workspaces.evict(live.ws_id)
                if store is not None:
                    self._close_off_loop(live.ws_id, store)

    def _off_the_books(self, live: _LiveRun) -> None:
        """Take a run whose task has NOT ended off the books — abandoned (:meth:`_abandon`), or still unwinding when a
        shutdown gave up on it. From here :meth:`_finished` finds nothing when the task ends, so its end is read by
        a callback of its own (:func:`_ended_off_the_books`), never left to asyncio's message-bearing traceback.
        Not in :meth:`_finished`'s early return: that return is also its normal second call — :meth:`_stop` and the
        task's done-callback both call it for one ended task, and the first call already read and logged its failure.
        Until it ends, the task still counts towards :data:`TASKS_PER_SLOT` (:meth:`_gate`)."""
        self._live.pop(live.run_id, None)
        live.engine.handles.pop(live.run_id, None)
        self._off_books.add(live.task)
        live.task.add_done_callback(self._off_books.discard)
        live.task.add_done_callback(lambda done, run_id=live.run_id: _ended_off_the_books(run_id, done))
        # claimed for as long as it may still write (``searched_elsewhere``), and no longer
        live.task.add_done_callback(lambda done, live=live: self._release_claim(live))
        if self.hosting.public:
            self._scout_finished(live)       # its end, as far as the service is concerned: its later one adds nothing

    def _scout_finished(self, live: _LiveRun) -> None:
        """A public scout's one line at its end (:data:`scout_log`): once, from :meth:`_finished` or, for a scout whose
        task has not ended, :meth:`_off_the_books` — the run id, the row's status, what the reservation settled at
        (or that it stands whole, when nobody knows what it spent) and its seconds. A start that failed before it was
        logged (:meth:`start_public` removed it again) logs no end either. Never raises."""
        if not live.started:
            return
        try:
            run = live.store.get_run(live.run_id)
        except sqlite3.Error:
            run = None
        status = run["status"] if run else "unknown"
        seconds = time.monotonic() - live.started
        if live.settled is None:
            scout_log.info("scout_finished run=%s status=%s settled_eur=none reserved_eur=%.2f seconds=%.1f",
                           live.run_id, status, live.reserved, seconds)
        else:
            scout_log.info("scout_finished run=%s status=%s settled_eur=%.2f seconds=%.1f",
                           live.run_id, status, live.settled, seconds)

    def _settle_spend(self, live: _LiveRun) -> None:
        """Public mode: replace the run's reservation with what it cost — the LARGER of the engine's live meter
        (on the run's handle, which is why this runs before the handle is dropped) and the row's last result
        snapshot, over whichever is known, times :data:`SETTLE_SAFETY` — so never below what was metered. With
        neither, the whole reservation stays: a cost nobody knows is never counted as nothing. The visitor's
        share is settled to the same figure, once, and only on the day it was reserved on. Runs inside the
        task's done-callback, so it must not raise: an error here would leave the row unsettled."""
        if not self.hosting.public:
            self._settle_workspace(live)
            return
        handle = live.engine.handles.get(live.run_id)
        meter = getattr(getattr(getattr(handle, "ctx", None), "llm", None), "meter", None)
        metered = getattr(meter, "total_eur", None)
        figures = [_row_cost(live.store, live.run_id)]
        if isinstance(metered, (int, float)) and not isinstance(metered, bool):
            figures.append(float(metered))
        known = [figure for figure in figures if figure is not None]
        if not known:
            return
        cost = max(known) * SETTLE_SAFETY
        if not self._settle_row(live.run_id, cost):
            return
        live.settled = cost
        totals = self._visitor_totals()
        if live.visitor and live.day == self._visitor_day:     # a scout reserved yesterday is yesterday's
            totals[live.visitor] = max(0.0, totals.get(live.visitor, 0.0) - live.reserved + cost)

    def _settle_workspace(self, live: _LiveRun) -> None:
        """Local and hosted: the workspace's ledger takes what the run cost in place of its reservation — the larger of
        the live meter and the row's last snapshot; nothing for a run that never got as far as a meter. A cost nobody
        knows leaves the reservation whole. Never raises (it runs inside the task's done-callback)."""
        handle = live.engine.handles.get(live.run_id)
        if handle is None:
            return
        ctx = getattr(handle, "ctx", None)
        metered = getattr(getattr(getattr(ctx, "llm", None), "meter", None), "total_eur", None)
        figures = [figure for figure in (metered, _row_cost(live.store, live.run_id))
                   if isinstance(figure, (int, float)) and not isinstance(figure, bool)]
        if ctx is not None and not figures:
            return
        try:
            settle_workspace_spend(live.store, live.run_id, float(max(figures, default=0.0)))
        except sqlite3.Error as exc:
            log.error("run %s: its cost could not be settled — the whole budget stays counted: %s", live.run_id,
                      type(exc).__name__)

    def _settle_row(self, run_id: str, cost_eur: float) -> bool:
        """``ControlPlane.settle_spend``, never raising: ``True`` when this call settled the run's row."""
        if self._control is None:
            return False
        try:
            return self._control.settle_spend(run_id, cost_eur)
        except (sqlite3.Error, ControlError) as exc:
            # the id and the type: today counts this run at its whole budget, and the operator must be able to see why
            log.error("run %s: its cost could not replace its reservation (%s); today counts its whole budget",
                      run_id, type(exc).__name__)
            return False

    def _close_off_loop(self, ws_id: str, store: Store) -> asyncio.Future[None] | None:
        """Close a scout's evicted or retired Store in a worker thread (ledger Ruling 26): ``Store.close()`` folds
        the WAL back with a TRUNCATE checkpoint that waits — up to its 5 s busy timeout — on any reader holding a
        snapshot, and on the loop that wait stalled every request and stream. Remembered until it is done, so
        a removal of the workspace (:meth:`_retire_public`) and :meth:`shutdown` wait for it; returned too.
        With no running loop, or its executor already shut down, it closes here rather than never (``None``)."""
        try:
            closing = asyncio.get_running_loop().run_in_executor(None, store.close)
        except RuntimeError:
            store.close()
            return None
        self._store_closes[ws_id] = closing
        closing.add_done_callback(lambda done, ws_id=ws_id: self._store_closed(ws_id, done))
        return closing

    def _store_closed(self, ws_id: str, done: asyncio.Future[None]) -> None:
        if self._store_closes.get(ws_id) is done:
            del self._store_closes[ws_id]
        failure = None if done.cancelled() else done.exception()
        if failure is not None:
            log.error("workspace %s: its database could not be closed after its scout ended (%s)", ws_id,
                      type(failure).__name__)

    def _release_claim(self, live: _LiveRun) -> None:
        claim, live.claim = live.claim, None
        if claim is not None:
            release_run(live.store.path.parent, live.run_id, claim)

    @staticmethod
    def _interrupt(live: _LiveRun) -> None:
        try:
            live.store.mark_interrupted(live.run_id)
        except sqlite3.Error:
            pass

    def _settle(self, live: _LiveRun, task: asyncio.Task[None]) -> None:
        """The engine closes its own runs. This is the net under it: a task cancelled before its
        first step never enters the engine's handler and would stay ``queued`` for ever."""
        failure = None if task.cancelled() else task.exception()
        if failure is not None:
            log.error("run %s ended outside the engine's handler: %s", live.run_id, type(failure).__name__)
        self._close_row(live, failure)

    def _close_row(self, live: _LiveRun, failure: BaseException | None = None) -> None:
        """The net under the engine's own closing of a run's row: still open, it becomes ``cancelled`` — or
        ``failed``, by the failure's type — with a final event so its stream ends. Never raises."""
        try:
            run = live.store.get_run(live.run_id)
            if not run or run["status"] in TERMINAL:
                return
            if failure is None:
                live.store.update_run(live.run_id, status="cancelled")
                live.store.add_event(live.run_id, "done", "Run cancelled.", {})
            else:
                message = f"The run stopped on an internal error: {type(failure).__name__}."
                live.store.update_run(live.run_id, status="failed", error=message)
                live.store.add_event(live.run_id, "error", message, {})
        except sqlite3.OperationalError as exc:      # a full disk, a write lock held too long
            log.error("run %s: its end could not be written (%s); trying again every minute", live.run_id,
                      type(exc).__name__)
            self._unwritten.add(live.ws_id)
        except sqlite3.Error:
            pass                     # the store was closed under it: the workspace is being deleted

    async def _stop(self, runs: list[_LiveRun], grace_s: float,
                    why: Literal["workspace", "shutdown"]) -> list[_LiveRun]:
        """Cancel, then wait. A run leaves the books when its task has ENDED, not when it was told
        to: while it unwinds (a Chromium page closing, a fetch in a worker thread) it still holds
        its slot, so it still counts against the caps. Returns the runs that outlasted the grace
        period — still in the books, still supervised; ``_finished`` takes them off when they end."""
        for live in runs:
            live.stopping = why
            if why == "shutdown":
                # the run is being stopped BY the server, and the supervisor records that itself as
                # "interrupted": without this the engine's own cancel path would first write
                # "Run cancelled." into the ledger, and the client would read a cancel nobody made
                handle = live.engine.handles.get(live.run_id)
                if handle is not None:
                    handle.shutdown = True
            if not live.engine.cancel(live.run_id):
                live.task.cancel()
        pending = [live.task for live in runs if not live.task.done()]
        if pending:
            await asyncio.wait(pending, timeout=grace_s)
        for live in runs:
            if live.task.done():
                self._finished(live.run_id, live.task)
        stuck = [live for live in runs if not live.task.done()]
        if stuck:
            log.warning("%d run(s) did not stop within %.0f s and are still unwinding: %s",
                        len(stuck), grace_s, ", ".join(live.run_id for live in stuck))
        return stuck

    async def stop_workspace(self, ws_id: str, grace_s: float = 10.0) -> int:
        """Cancel every live run of one workspace and wait for them to unwind. Returns how many
        ENDED. A run that outlasts the grace period stays in the books — ``active(ws_id)`` says so
        — and no new run is admitted into the workspace while this is waiting.

        To delete a workspace use ``delete_workspace``: between this returning and a separate
        ``Workspaces.delete`` a new run could be admitted into the directory that is going away."""
        with self._no_admission(ws_id):
            runs = [r for r in self._live.values() if r.ws_id == ws_id]
            stuck = await self._stop(runs, grace_s, "workspace")
            return len(runs) - len(stuck)

    async def delete_public_run(self, token: str, delete_token: str, grace_s: float = 10.0) -> bool:
        """A visitor deleting their own scout (public mode) — only with the delete token minted beside its share
        token (ledger Ruling 16 REVISED). The run stopped if it is live, its workspace retired on the event loop
        (:meth:`_retire_public`), then the removal ended off it by :func:`finish_scout_removal` — the directory,
        the handle (after which the link answers exactly as a token never issued), the record by ids. ``False``,
        one answer for all, for a malformed or unknown token and a wrong delete token: the route answers them with
        the same 404. ``RunRefused("workspace_busy")`` when a concurrent request (or the retention sweep) is removing
        the scout right now — it still exists, and a 404 would make the owner's page forget it and its delete token
        (B2 review access-4) — or when the run will not stop; ``OSError`` when the directory could not be removed,
        and ``sqlite3.Error`` when the deletion could not be recorded with its row (audit R1): in each case the
        handle is kept, and the visitor's retry finishes the job.

        Shielded from its request (peer finding 10): the directory goes in a worker thread a cancel cannot stop,
        and a deletion cut off after it — a closed tab, a proxy's timeout — left the handle resolving to a scout
        that was gone, and no record a restore could be checked against. Once begun, it runs to its end."""
        control = self._public_control()
        deleting = asyncio.ensure_future(self._delete_public(control, token, delete_token, grace_s))
        try:
            return await asyncio.shield(deleting)
        except asyncio.CancelledError:
            deleting.add_done_callback(_orphaned_deletion)
            raise

    async def _delete_public(self, control: ControlPlane, token: str, delete_token: str, grace_s: float) -> bool:
        """The whole of :meth:`delete_public_run`. The checks and the admission hold happen in the task's first
        step, with no await between them, so of two deletes of one scout only the first proceeds."""
        found = control.public_run(token) if control.public_delete_allowed(token, delete_token) else None
        if found is None:
            return False
        run_id, ws_id = found
        if self._stopping[ws_id]:
            raise RunRefused("workspace_busy", _BEING_REMOVED)
        with self._no_admission(ws_id):
            await self._stop_all(ws_id, grace_s)
            await self._retire_public(ws_id)
            await asyncio.to_thread(finish_scout_removal, self.workspaces, control, ws_id, run_id, reason="owner")
        return True

    async def _retire_public(self, ws_id: str) -> None:
        """The event loop's half of removing an anonymous scout: its id retired, so no request can reopen it, and a
        Store still cached — an abandoned scout's (:meth:`_abandon`) — closed in a worker thread like an evicted
        one; this returns once every such close has finished, so no checkpoint writes into a directory about to be
        removed. :func:`finish_scout_removal`, in a worker thread, is the other half. The caller holds
        :meth:`_no_admission` for both, so a second removal of the same scout never races this one.
        ``ValueError`` for a ``ws_id`` that is not a workspace id."""
        closing = [self._store_closes.get(ws_id)]                 # an ended scout's evicted Store, still closing
        store = self.workspaces.retire(ws_id)
        if store is not None:
            closing.append(self._close_off_loop(ws_id, store))
        pending = [future for future in closing if future is not None]
        if pending:
            await asyncio.wait(pending)

    async def delete_workspace(self, ws_id: str, grace_s: float = 10.0, *, retire: bool = False) -> None:
        """Stop the workspace's runs, then delete it, with no gap a new run could slip into. If a
        run has not ended within the grace period NOTHING is deleted and ``RunRefused`` says so:
        closing the database under a task that is still writing loses its last words, and removing
        the directory under it leaves the task running against nothing. ``retire=True`` — the
        client's own account deletion — refuses the id for the rest of the process
        (:meth:`Workspaces.delete`), so no request already in flight can start a run in it."""
        self.workspaces.check_id(ws_id)                         # ValueError on anything that is not an id
        with self._no_admission(ws_id):
            await self._stop_all(ws_id, grace_s)
            self.workspaces.delete(ws_id, retire=retire)        # no await since the check: nothing got in

    async def _stop_all(self, ws_id: str, grace_s: float) -> None:
        """Every run of the workspace ended, or ``RunRefused`` — before anything of it is deleted. The
        caller holds :meth:`_no_admission`, so nothing new is admitted while this waits."""
        if await self._stop([r for r in self._live.values() if r.ws_id == ws_id], grace_s, "workspace"):
            raise RunRefused("workspace_busy", "A run in this workspace has not stopped yet. Nothing was "
                                               "deleted — try again in a minute.")

    @contextmanager
    def _no_admission(self, ws_id: str) -> Iterator[None]:
        # counted, not flagged: a double-submitted delete must not reopen the door when the first one returns
        self._stopping[ws_id] += 1
        try:
            yield
        finally:
            self._stopping[ws_id] -= 1
            if not self._stopping[ws_id]:
                del self._stopping[ws_id]

    def reconcile_on_boot(self) -> int:
        """Every ``queued``/``running``/``awaiting_user`` row nothing stands behind becomes
        ``interrupted``, with a final event so its stream ends. Returns how many.

        "Nothing stands behind" means: no task in this process and — local mode, where the terminal's
        ``run`` command writes the same file — no other process's claim (:func:`claim_run`). A
        workspace whose database cannot be read is logged and skipped: one damaged file must not keep
        every other tenant's service from starting.

        Public mode: a scout closed here keeps its whole reservation (HANDOFF §6). The process it ran in
        died before it could settle, and what it spent after its last snapshot is unknown — so the day
        counts its full budget rather than a guess."""
        alive = set(self._live)
        closed = 0
        for ws_id, store in self.workspaces.each_store():
            try:
                keep = alive if self.hosting.internet_facing else alive | {
                    run_id for run_id in store.active_run_ids() if claimed_elsewhere(store.path.parent, run_id)}
                closed += store.reconcile_interrupted(keep=keep)
                for domain in store.unfinished_erasures():      # no name is kept: only filing it again finishes it
                    log.warning("an erasure at %s in workspace %s is not finished; file it again", domain, ws_id)
            except Exception as exc:  # noqa: BLE001 — see each_store: the next workspace still gets its turn
                _skipped(ws_id, "could not be reconciled at boot", exc, None)
        return closed

    def reconcile_lost(self) -> int:
        """Between two boots, what :meth:`reconcile_on_boot` does at one: a row that says it is going and has nothing
        behind it — its end could not be written, or the terminal it ran in was closed — becomes ``interrupted``, or it
        would say "running" until the next restart. Returns how many. Asked every minute (``server``), so it looks only
        where there can be one: a local server's workspace, and those whose run could not write its end. A row younger
        than a minute is left alone, because a terminal's run is written a moment before it is claimed."""
        settled = (self._clock() - timedelta(minutes=1)).isoformat(timespec="seconds")
        closed = 0
        for ws_id in list(self._unwritten) if self.hosting.internet_facing else [LOCAL]:
            try:
                # a scout's own Store is closed once its run has ended (Workspaces.evict)
                with (self.workspaces.reading(ws_id) if self.hosting.public
                      else nullcontext(self.workspaces.store_for(ws_id))) as store:
                    closed += sum(self._close_lost(store, run_id) for run_id in store.active_run_ids(settled))
                    if all(run_id in self._live for run_id in store.active_run_ids()):
                        self._unwritten.discard(ws_id)       # not while a row is too young to be judged
            except ValueError:
                self._unwritten.discard(ws_id)               # the workspace was removed: nothing is left to close
            except sqlite3.Error:
                continue             # still full, or busy: the next minute
        return closed

    def _close_lost(self, store: Store, run_id: str) -> bool:
        """Close a run's open row as ``interrupted``, unless something stands behind it: a task of this process, or a
        claim (:func:`claim_run`). Where there are no claims to read, a terminal's run cannot be told from a lost one."""
        if run_id in self._live or (fcntl is None and not self.hosting.internet_facing) \
                or claimed_elsewhere(store.path.parent, run_id):
            return False
        return store.mark_interrupted(run_id, error=LOST_ERROR, message=LOST_MESSAGE)

    def sweep_all(self, now: datetime | None = None, failures: list[tuple[str, str]] | None = None, *,
                  results: bool = True) -> dict[str, int]:
        """The retention sweep over every workspace (``identity/12`` §6.4). The caller decides when:
        at boot and daily. ``results`` False leaves what is the owner's own (``Store.sweep``): what a local server does
        by itself, where the owner decides when their results go.

        A workspace that cannot be opened or swept is logged and skipped, and the walk goes on — so
        a damaged file early in the order cannot keep personal data past retention in every
        workspace after it. The totals then carry ``"failed"``; ``failures`` gets ``(id, type)``."""
        total = {"workspaces": 0, "payloads": 0, "runs": 0, "events": 0}
        skipped: list[tuple[str, str]] = []
        for ws_id, store in self.workspaces.each_store(skipped):
            try:
                swept = store.sweep(payload_days=self.hosting.payload_retention_days,
                                    result_days=self.hosting.retention_days if results else None, now=now)
            except Exception as exc:  # noqa: BLE001 — see each_store
                _skipped(ws_id, "could not be swept", exc, skipped)
                continue
            total["workspaces"] += 1
            for key, count in swept.items():
                total[key] = total.get(key, 0) + count
        if skipped:
            total["failed"] = len(skipped)
            if failures is not None:
                failures.extend(skipped)
        return total

    async def sweep_public(self, now: datetime | None = None,
                           failures: list[tuple[str, str]] | None = None,
                           swept: list[tuple[str, str]] | None = None) -> int:
        """Anonymous retention (public mode): every scout older than ``Hosting.anon_retention_days`` goes
        whole — its workspace directory, then its control row — so its link stops working the day its
        data goes, and each deletion is recorded by its ids. Never one whose run is live or being deleted: the
        next sweep takes it. Each removal is retired on the event loop (:meth:`_retire_public`) and ended off it
        (:func:`finish_scout_removal`). The row goes only once the directory has, and with its record: a removal
        that fails — its directory, or its database (audit, B1c review R1) — is logged by the workspace's id and
        the error's type, its row kept, and the sweep goes on to the next scout; the next sweep finishes it — the
        row is the only way any sweep can find the directory again. Returns how many went; ``failures`` gets
        ``(workspace id, error type)`` for the rest, as ``sweep_all``'s does, and ``swept`` gets ``(workspace id,
        run id)`` of each that went — the server forgets what its routes kept of them (``server._sweep``).

        Then the directories no row points to (audit R7): a crash between a directory and its row, or a restore
        of the volume without the control database, left one no sweep could ever find. Removed once they are
        older than one retention period (:meth:`_orphans`), counted in the log.

        On the event loop, not in the retention sweep's thread: which runs are live is the supervisor's
        to know, and this class is loop-affine."""
        control = self._public_control()
        moment = (now or self._clock()).astimezone(timezone.utc)
        horizon = moment - timedelta(days=self.hosting.anon_retention_days)
        deleted = 0
        for run_id, ws_id in control.public_runs_older_than(horizon.isoformat(timespec="seconds")):
            if self.active(ws_id) or self._stopping[ws_id]:
                continue
            try:
                with self._no_admission(ws_id):
                    with suppress(ValueError):  # the row names no workspace id: no directory of ours can hold it
                        await self._retire_public(ws_id)
                    await asyncio.to_thread(finish_scout_removal, self.workspaces, control, ws_id, run_id,
                                            reason="retention")
            except (OSError, sqlite3.Error, ControlError) as exc:
                _skipped(ws_id, "could not be deleted by the anonymous retention sweep", exc, failures)
                continue
            deleted += 1
            if swept is not None:
                swept.append((ws_id, run_id))
        removed = 0
        for ws_id in await asyncio.to_thread(self._orphans, control, horizon):
            if self.active(ws_id) or self._stopping[ws_id]:
                continue
            try:
                with self._no_admission(ws_id):
                    await self._retire_public(ws_id)
                    await asyncio.to_thread(self.workspaces.purge, ws_id)
            except OSError as exc:
                _skipped(ws_id, "could not be removed by the anonymous retention sweep", exc, failures)
                continue
            removed += 1
        if removed:
            log.warning("anonymous retention: removed %d workspace director%s no scout pointed to, each older than "
                        "%d days", removed, "y" if removed == 1 else "ies", self.hosting.anon_retention_days)
        return deleted

    def _orphans(self, control: ControlPlane, horizon: datetime) -> list[str]:
        """Workspace directories no scout's row points to, untouched since before ``horizon``: the newest time the
        directory or anything directly in it was changed. Never a hosted account's workspace (a data dir that served
        accounts before), never one a scout is being started in (its directory exists a moment before its row, and is
        new). In a worker thread: it reads the disk."""
        named = control.public_workspace_ids()
        found = []
        for ws_id in self.workspaces.all_ids():
            if ws_id == LOCAL or ws_id in named or control.get_workspace(ws_id) is not None:
                continue
            path = self.workspaces.base.data_dir / "ws" / ws_id
            try:
                touched = max([path.stat().st_mtime, *(entry.stat().st_mtime for entry in path.iterdir())])
            except OSError:
                continue                        # gone meanwhile, or unreadable: not this sweep's to judge
            if touched < horizon.timestamp():
                found.append(ws_id)
        return found

    async def shutdown(self, grace_s: float = 20.0) -> None:
        """Cancel what is running, say so honestly on each row, checkpoint and close the stores — the ones
        still closing in a worker thread (:meth:`_close_off_loop`) included, before the process goes."""
        self._closing = True
        for live in await self._stop(list(self._live.values()), grace_s, "shutdown"):
            # the process is going away with this task still unwinding: its row says so now, because
            # after close_all() nothing can write it (the next boot's reconcile would, a restart later)
            if live.watchdog is not None:
                live.watchdog.cancel()
            if self._live.get(live.run_id) is not live:
                continue                         # abandoned while the shutdown waited: its reservation stays whole
            self._interrupt(live)
            self._settle_spend(live)             # what it has spent so far: its _finished will find nothing to do
            self._off_the_books(live)
            self._release_claim(live)
        if self._store_closes:
            await asyncio.wait(list(self._store_closes.values()))
        self.workspaces.close_all()
