"""The control plane — accounts, workspaces, sessions, invites, audit and the GLOBAL erasure index.

``docs/adr/0011`` isolates clients *by file*: everything a workspace collects lives in its own
directory (``tenancy.py``). This module is the one database that is shared, so it holds only what
has to be: who may sign in, which workspace they belong to, and the hashes of people who asked to be
forgotten. It never holds a lead, a page, a document or an OpenAI key.

Three rules shape it:

* **No bearer secret is stored.** Session, invite and reset tokens are kept as
  ``HMAC-SHA256(PHIUTO_SECRET, token)``. A copy of this file — a backup, a stolen volume — does not
  let anyone sign in. In local mode there is no secret, so a random pepper is kept in ``meta``;
  that is the demo's trade (``docs/adr/0009``), not the hosted product's.
* **The erasure index reaches every workspace, and says who put each hash there.** A person erased
  through any workspace is never collected again by any workspace (``identity/12:349``) — that reach
  is the point, and it is kept. But reach without a record is a weapon: any one client could insert
  hashes that blank every other client's results, with no way to tell who had done it and no way to
  undo it. So each row carries the workspace that asked (empty = the operator's ``admin erase``) and
  the moment it was asked, and :meth:`ControlPlane.remove_erasure_hash` lifts one, audited. This
  departs from ``identity/12:349``'s "no tenant attribution"; ``docs/legal/README.md`` row *l* had
  already found that the audit log and the matching timestamps attributed erasures anyway, so what
  changes here is that the attribution is honest and actionable rather than incidental.
  Its pepper is derived from ``PHIUTO_SECRET`` and is *not* stored beside the hashes. Consequence:
  rotating ``PHIUTO_SECRET`` signs everyone out and orphans every erasure hash — re-apply erasures
  after a rotation (``backend/DEPLOY.md``; ``backend/deploy/`` holds the compose and firewall files,
  not the operator guide).
* **The audit log carries identifiers and counts, never a person's values** (``identity/12`` §6.4).
  ``actor`` is a user id or ``"operator"`` — or, for an anonymous scout's deletion, ``"visitor"`` or
  ``"retention"`` — not an e-mail address, so deleting a workspace leaves nothing personal behind in it.
* **Public mode adds two tables and nothing about a visitor** (ledger Rulings 3 and 16 REVISED):
  ``public_runs`` maps the SHA-256 of an anonymous scout's share token — and of its separate delete
  token — to the engine's internal run id and the workspace it runs in; neither token is stored, and
  the run id opens nothing. ``run_spend`` holds each run's reservation of its whole budget, replaced by
  what it really cost once it has ended, for the service-wide daily € ceiling. No address, no hash of
  one, no website and no name: the per-address limits live in memory (``auth.RateLimiter``). The two
  tokens are hashed PLAIN, not with the secret like the tokens above: each is 128 random bits, so there
  is nothing to guess from a stolen hash, and rotating ``PHIUTO_SECRET`` must not kill every link a
  visitor was given. ``booking_tokens`` (K1) maps the SHA-256 of each booking page's token to its scout's
  run, workspace and lead — never a prospect's name, address or booking: those stay with the provider.

One connection, ``check_same_thread=False`` and an ``RLock`` — the same shape as ``store.py``. The
hosted product is exactly one process (spec §5.4); the operator CLI may open the same file beside
it, which WAL and ``busy_timeout`` make safe.

**No cursor ever leaves the lock.** The server reads this database from several threads at once
(the auth dependency runs in the thread pool, ``/healthz`` and the stores' erasure callback
elsewhere) and SQLite keeps its error code *per connection*. A cursor that is stepped after the
lock is released races another thread's statement: a constraint violation can be read back as
success — a refused sign-up then commits half-done — and a multi-row read can return another
thread's uncommitted rows. So every statement is executed **and fetched** inside the lock
(``_one`` / ``_all`` / ``_run``), and a transaction holds the lock from ``BEGIN`` to ``COMMIT``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterator, Mapping, Sequence

from .hosting import MIN_SECRET_CHARS, Hosting
from .redact import scrub

if TYPE_CHECKING:
    from .store import Store

log = logging.getLogger("phiuto.control")

# Ledger Ruling 16 REVISED: an anonymous scout is found by the SHA-256 of its share token; its engine run id —
# 48 bits, and B1's plaintext key of this table — opens nothing. Kept apart so _migrate can recreate it.
_PUBLIC_RUNS = """
CREATE TABLE IF NOT EXISTS public_runs (
  token_sha256 TEXT NOT NULL UNIQUE, delete_sha256 TEXT NOT NULL,
  run_id TEXT NOT NULL PRIMARY KEY, workspace_id TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS public_runs_by_created ON public_runs(created_at);
"""
# K1 (ledger Ruling 77): a scout's booking pages, each found by the SHA-256 of its token — derived, never stored
# (booking.page_token) — as the scout is by its share token's. Ids and a time only: which scout, which lead, when it was
# minted. No end of its own (K1f): a page lives exactly as long as its scout, read from the scout's row at read time.
_BOOKING_TOKENS = """
CREATE TABLE IF NOT EXISTS booking_tokens (
  token_hash TEXT PRIMARY KEY, ws_id TEXT NOT NULL, run_id TEXT NOT NULL, lead_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS booking_tokens_by_run ON booking_tokens(run_id);
"""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
  website TEXT NOT NULL DEFAULT '', profile_json TEXT NOT NULL DEFAULT '{}',
  terms_version TEXT NOT NULL DEFAULT '', terms_accepted_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  email TEXT NOT NULL UNIQUE, pw_hash TEXT NOT NULL, created_at TEXT NOT NULL,
  last_login_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS users_by_workspace ON users(workspace_id);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL, last_seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_by_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS invites (
  token_hash TEXT PRIMARY KEY, workspace_id TEXT REFERENCES workspaces(id) ON DELETE CASCADE,
  workspace_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE TABLE IF NOT EXISTS password_resets (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE TABLE IF NOT EXISTS audit (
  ts TEXT NOT NULL, workspace_id TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL, action TEXT NOT NULL,
  detail_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS audit_by_workspace ON audit(workspace_id);
CREATE TABLE IF NOT EXISTS erasure_global (
  hash TEXT PRIMARY KEY, created_at TEXT NOT NULL, workspace_id TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS run_spend (
  run_id TEXT PRIMARY KEY, day TEXT NOT NULL, cost_eur REAL NOT NULL, ts TEXT NOT NULL,
  settled INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS run_spend_by_day ON run_spend(day);
""" + _PUBLIC_RUNS + _BOOKING_TOKENS

WORKSPACE_STATUSES = ("active", "disabled")
INVITE_TTL_HOURS = 168          # seven days (spec §5.1)
RESET_TTL_HOURS = 24
MAX_TOKEN_CHARS = 512           # a cookie longer than this is not ours; do not spend an HMAC on it
# Not a policy, an overflow guard: a nonsense PHIUTO_SESSION_DAYS must not push ``datetime`` past
# year 9999 and turn every login into a 500.
MAX_SESSION_DAYS = 3650
# Sliding expiry moves on at most once a minute per session: a page that fires ten requests must
# not turn into ten writes on the one shared database.
_SLIDE_EVERY = timedelta(seconds=60)
# A public scout's share token and delete token: secrets.token_hex(16), 128 bits. Anything else is not one and
# never reaches SQL (used with fullmatch — "$" would let a trailing newline through).
_PUBLIC_TOKEN = re.compile(r"[a-f0-9]{32}")
PUBLIC_DELETED = "public_run.deleted"       # the audit action of a deleted scout (Ruling 39)


def _is_euros(value: object) -> bool:
    """A finite number of euros, 0 or more. SQLite stores ``nan`` as NULL, and a ``nan`` in a sum compares false with
    every ceiling for the rest of the period."""
    return (not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and value >= 0)


def is_public_token(value: object) -> bool:
    """Whether ``value`` has a public token's shape — the one test, the public routes' too (``api/deps``)."""
    return isinstance(value, str) and _PUBLIC_TOKEN.fullmatch(value) is not None


def _sha256(token: str) -> str:
    """What is kept of a public token: its plain SHA-256 (see the module docstring for why not keyed)."""
    return hashlib.sha256(token.encode()).hexdigest()


class ControlError(Exception):
    """A control-plane refusal. The message is written for the person who caused it."""


class EmailTaken(ControlError):
    def __init__(self) -> None:
        super().__init__("That e-mail address already has an account. Sign in instead.")


class InviteInvalid(ControlError):
    def __init__(self) -> None:
        super().__init__("This invitation link is not valid: it was already used, has expired, or was mistyped. "
                         "Ask us for a new one.")


class UnknownWorkspace(ControlError):
    def __init__(self, workspace_id: str) -> None:
        super().__init__(f"There is no workspace {workspace_id!r}.")


@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    created_at: str
    status: str = "active"
    website: str = ""
    profile: dict[str, Any] = field(default_factory=dict)
    terms_version: str = ""
    terms_accepted_at: str = ""

    @property
    def active(self) -> bool:
        return self.status == "active"


@dataclass(frozen=True)
class User:
    id: str
    workspace_id: str
    email: str
    pw_hash: str = field(repr=False)
    created_at: str = ""
    last_login_at: str = ""


@dataclass(frozen=True)
class Session:
    token_hash: str = field(repr=False)
    user_id: str = ""
    created_at: str = ""
    expires_at: str = ""
    last_seen_at: str = ""


@dataclass(frozen=True)
class Invite:
    token_hash: str = field(repr=False)
    workspace_id: str | None = None     # None = accepting it creates a workspace
    workspace_name: str = ""
    created_at: str = ""
    expires_at: str = ""
    used_at: str | None = None


def normalise_email(email: str) -> str:
    return email.strip().lower()


def storable(text: str) -> bool:
    """``False`` for text SQLite cannot bind — in practice a lone surrogate, which ``json.loads``
    produces from ``"\\ud800"`` and pydantic accepts as a ``str``."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _scrub_pair(key: str, value: str) -> str:
    # redact.scrub knows the header form ("x-openai-key: <anything>"); show it the pair as a log line would
    prefix = f"{key}: "
    cleaned = scrub(prefix + value)
    return cleaned[len(prefix):] if cleaned.startswith(prefix) else scrub(value)


def _scrubbed(value: Any) -> Any:
    """An audit detail with every string passed through :func:`scrub` — **before** it is serialised.
    Scrubbing the JSON text instead lets the redaction pattern eat an escaping backslash, and one
    row of invalid JSON then breaks every listing that includes it."""
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, dict):
        return {scrub(str(k)): _scrub_pair(str(k), v) if isinstance(v, str) else _scrubbed(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_scrubbed(item) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return scrub(str(value))


def erasure_pepper_for(secret: str) -> str:
    """The erasure pepper a given ``PHIUTO_SECRET`` derives — the one place the derivation is written.
    Only hashes are kept, so an erasure filed under an earlier secret cannot be re-hashed; what CAN be
    done is to keep asking under the pepper that secret derived (:func:`previous_erasure_peppers`)."""
    return hmac.new(secret.encode(), b"erasure-pepper", hashlib.sha256).hexdigest()


def previous_erasure_peppers(hosting: Hosting) -> tuple[str, ...]:
    """The peppers of ``PHIUTO_SECRET_PREVIOUS`` (spec §5.1, decision 5), for
    ``Workspaces(previous_peppers=…)``: after a rotation the people who were erased under the old
    secret stay erased. Sessions are deliberately NOT carried over — a rotation signs everyone out."""
    return tuple(erasure_pepper_for(secret) for secret in hosting.previous_secrets if secret)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    # one fixed shape (UTC, whole seconds) so that timestamps also compare correctly as TEXT in SQL
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp)


class ControlPlane:
    def __init__(self, path: Path, secret: str = "", *, clock: Callable[[], datetime] | None = None,
                 require_secret: bool = False, session_max_days: int | None = None) -> None:
        if require_secret and len(secret) < MIN_SECRET_CHARS:
            # without this, wiring that forgets the secret would quietly hash tokens with a pepper
            # stored beside them — and every test would still pass
            raise ControlError(f"Hosted mode needs PHIUTO_SECRET (at least {MIN_SECRET_CHARS} characters) to hash "
                               "session, invite and reset tokens. Refusing to fall back to the local demo's pepper, "
                               "which is stored in the same file as the hashes.")
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._secret = secret
        self._clock = clock or _utc_now
        # Spec §5.1 (decided 2026-09-21): sliding expiry alone lets a stolen cookie that is used once a
        # fortnight live for ever, so a session also dies ``session_max_days`` after it was CREATED,
        # however warm it was kept. ``None`` (the local demo, and every older caller) keeps sliding only.
        self._session_max = (timedelta(days=min(max(1, session_max_days), MAX_SESSION_DAYS))
                             if session_max_days else None)
        self._lock = threading.RLock()
        self._closed = False
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        _owner_only(path)   # password hashes live here; SQLite gives -wal/-shm the main file's mode
        with self._lock:
            # secure_delete, as in store.py: a deleted account's e-mail, password hash, website and
            # profile are zeroed in the file rather than left in free pages — and in every later
            # backup, which copies free pages too. It is per connection, like busy_timeout.
            for pragma in ("journal_mode=WAL", "synchronous=NORMAL", "busy_timeout=5000", "foreign_keys=ON",
                           "secure_delete=ON"):
                self._db.execute(f"PRAGMA {pragma}")
            self._db.executescript(_SCHEMA)
            self._migrate()
        self._token_key = (secret or self._local_pepper("token_pepper")).encode()

    def _migrate(self) -> None:
        """Columns added to a table that already exists in a deployment's file. ``CREATE TABLE IF NOT
        EXISTS`` leaves such a table exactly as it was, so a control database written before erasure
        attribution existed would keep a two-column ``erasure_global`` and fail every insert into it.
        Called with the lock held, from ``__init__`` only."""
        def columns(table: str) -> set[str]:
            return {str(row["name"]) for row in self._db.execute(f"PRAGMA table_info({table})").fetchall()}

        if (have := columns("erasure_global")) and "workspace_id" not in have:
            # rows written before this: attributed to nobody, which is what was in fact recorded
            self._db.execute("ALTER TABLE erasure_global ADD COLUMN workspace_id TEXT NOT NULL DEFAULT ''")
        if (have := columns("run_spend")) and "settled" not in have:
            # every row written before reservations existed was a run's final cost, recorded at its end
            self._db.execute("ALTER TABLE run_spend ADD COLUMN settled INTEGER NOT NULL DEFAULT 0")
            self._db.execute("UPDATE run_spend SET settled=1")
        if (have := columns("public_runs")) and "token_sha256" not in have:
            # B1's shape keyed a scout by its 48-bit run id, in plaintext: the credential Ruling 16 REVISED
            # retires. Public mode never shipped with it, so the table is recreated rather than converted — no
            # row of it may open a scout by its run id again. Counted, so the operator knows what was orphaned.
            orphaned = int(self._db.execute("SELECT count(*) FROM public_runs").fetchone()[0])
            self._db.execute("DROP TABLE public_runs")
            self._db.executescript(_PUBLIC_RUNS)
            log.warning("control plane: public_runs had the pre-v1.0 shape (a scout keyed by its run id) and was "
                        "recreated; %d scout(s) recorded in it can no longer be opened or swept by retention",
                        orphaned)
        if "expires_at" in columns("booking_tokens"):
            # K1 kept each booking page's own end, fixed from the retention of the day it was minted (NOT NULL, so
            # every insert without it would fail); a page ends with its scout now (K1f). Its pages are kept. Checked
            # again under the write lock (K1g LOW b; audit L4-08: two servers opening one K1 file both saw the column,
            # and the second's DROP failed — 5 of 48 concurrent opens did not start).
            with self._tx() as db:
                if "expires_at" in columns("booking_tokens"):
                    db.execute("ALTER TABLE booking_tokens DROP COLUMN expires_at")

    @classmethod
    def for_hosting(cls, path: Path, hosting: Hosting, *, clock: Callable[[], datetime] | None = None) -> ControlPlane:
        """How ``server.py`` and the operator CLI open it: an internet-facing server (hosted or public)
        then cannot run without the secret. Sessions exist in hosted mode only."""
        return cls(path, hosting.secret, clock=clock, require_secret=hosting.internet_facing,
                   session_max_days=hosting.session_max_days if hosting.hosted else None)

    # -- low level: each helper finishes its statement, fetch included, before it lets go of the lock
    def _execute(self, sql: str, args: tuple[Any, ...]) -> sqlite3.Cursor:
        try:
            return self._db.execute(sql, args)
        except UnicodeEncodeError:
            raise ControlError("That text contains characters that cannot be stored. Remove them and try "
                               "again.") from None

    def _one(self, sql: str, args: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._execute(sql, args).fetchone()

    def _all(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._execute(sql, args).fetchall()

    def _run(self, sql: str, args: tuple[Any, ...] = ()) -> int:
        """A write; returns the number of rows it changed."""
        with self._lock:
            return self._execute(sql, args).rowcount

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        """One atomic write group. ``BEGIN IMMEDIATE`` takes the write lock up front, so two
        processes (the server and the operator CLI) cannot both pass a check-then-write."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def _now(self) -> datetime:
        return self._clock()

    def _local_pepper(self, key: str) -> str:
        with self._lock:
            self._db.execute("INSERT OR IGNORE INTO meta(key,value) VALUES(?,?)", (key, secrets.token_hex(32)))
            return str(self._db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()["value"])

    def _token_hash(self, raw_token: str) -> str:
        return hmac.new(self._token_key, raw_token.encode("utf-8", "ignore"), hashlib.sha256).hexdigest()

    @staticmethod
    def _usable(raw_token: str | None) -> bool:
        return bool(raw_token) and len(raw_token or "") <= MAX_TOKEN_CHARS

    # -- workspaces
    @staticmethod
    def _workspace(row: sqlite3.Row | None) -> Workspace | None:
        if row is None:
            return None
        try:
            profile = json.loads(row["profile_json"] or "{}")
        except ValueError:
            profile = {}
        return Workspace(id=row["id"], name=row["name"], created_at=row["created_at"], status=row["status"],
                         website=row["website"], profile=profile if isinstance(profile, dict) else {},
                         terms_version=row["terms_version"], terms_accepted_at=row["terms_accepted_at"])

    def _insert_workspace(self, name: str, website: str) -> str:
        for _ in range(5):   # 48 random bits: a collision is not expected, and must not become a 500
            ws_id = secrets.token_hex(6)
            try:
                self._run("INSERT INTO workspaces(id,name,created_at,website) VALUES(?,?,?,?)",
                          (ws_id, name.strip() or "Workspace", _iso(self._now()), website.strip()))
                return ws_id
            except sqlite3.IntegrityError:
                continue
        raise ControlError("Could not allocate a workspace id. Try again.")

    def create_workspace(self, name: str, website: str = "") -> Workspace:
        workspace = self.get_workspace(self._insert_workspace(name, website))
        assert workspace is not None
        return workspace

    def get_workspace(self, ws_id: str) -> Workspace | None:
        return self._workspace(self._one("SELECT * FROM workspaces WHERE id=?", (ws_id,)))

    def list_workspaces(self) -> list[Workspace]:
        rows = self._all("SELECT * FROM workspaces ORDER BY rowid")      # oldest first
        return [w for w in map(self._workspace, rows) if w is not None]

    def update_workspace(self, ws_id: str, *, name: str | None = None, website: str | None = None,
                         profile: dict[str, Any] | None = None) -> Workspace | None:
        changes: dict[str, str] = {}
        if name is not None:
            changes["name"] = name.strip() or "Workspace"
        if website is not None:
            changes["website"] = website.strip()
        if profile is not None:
            changes["profile_json"] = json.dumps(profile, ensure_ascii=False)
        if changes:   # column names come from the three literals above, never from a caller
            assignments = ", ".join(f"{column}=?" for column in changes)
            self._run(f"UPDATE workspaces SET {assignments} WHERE id=?", (*changes.values(), ws_id))
        return self.get_workspace(ws_id)

    def set_workspace_status(self, ws_id: str, status: str) -> bool:
        """Disabling also signs every member out: a disabled workspace is usually a response to
        abuse or a leaked password, and re-enabling it should not revive the old sessions."""
        if status not in WORKSPACE_STATUSES:
            raise ValueError(f"status must be one of {WORKSPACE_STATUSES}, not {status!r}")
        with self._tx() as db:
            changed = db.execute("UPDATE workspaces SET status=? WHERE id=?", (status, ws_id)).rowcount == 1
            if changed and status == "disabled":
                db.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE workspace_id=?)",
                           (ws_id,))
        return changed

    def delete_workspace(self, ws_id: str) -> bool:
        """Removes the workspace with its users, sessions, invites and reset links. The audit rows
        stay — they are identifiers and counts, and they are the record that the deletion happened.
        So do its rows in ``erasure_global``: a person who asked to be forgotten stays forgotten
        after the client that filed it has gone, and the workspace id on the row stays as the record
        of who filed it — the same opaque id the audit rows already keep.
        Spelled out rather than left to ``ON DELETE CASCADE``: that only holds on a connection that
        set ``foreign_keys=ON``, and this must hold on any."""
        with self._tx() as db:
            members = "(SELECT id FROM users WHERE workspace_id=?)"
            db.execute(f"DELETE FROM sessions WHERE user_id IN {members}", (ws_id,))
            db.execute(f"DELETE FROM password_resets WHERE user_id IN {members}", (ws_id,))
            db.execute("DELETE FROM users WHERE workspace_id=?", (ws_id,))
            db.execute("DELETE FROM invites WHERE workspace_id=?", (ws_id,))
            deleted = db.execute("DELETE FROM workspaces WHERE id=?", (ws_id,)).rowcount == 1
        self._checkpoint()
        return deleted

    def _checkpoint(self) -> None:
        """Deleted means gone from the file: under WAL the old pages stay readable in the log until
        it is folded back and truncated. Best effort — the operator CLI's connection can hold it
        back, and :meth:`close` tries again."""
        try:
            with self._lock:
                if not self._db.in_transaction:
                    self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        except sqlite3.Error:
            pass

    def accept_terms(self, ws_id: str, version: str) -> bool:
        return self._run("UPDATE workspaces SET terms_version=?, terms_accepted_at=? WHERE id=?",
                         (version, _iso(self._now()), ws_id)) == 1

    # -- users
    @staticmethod
    def _user(row: sqlite3.Row | None) -> User | None:
        if row is None:
            return None
        return User(id=row["id"], workspace_id=row["workspace_id"], email=row["email"], pw_hash=row["pw_hash"],
                    created_at=row["created_at"], last_login_at=row["last_login_at"])

    def _insert_user(self, workspace_id: str, email: str, password_hash: str) -> str:
        user_id = secrets.token_hex(8)
        try:
            self._run("INSERT INTO users(id,workspace_id,email,pw_hash,created_at) VALUES(?,?,?,?,?)",
                      (user_id, workspace_id, normalise_email(email), password_hash, _iso(self._now())))
        except sqlite3.IntegrityError as exc:
            if "users.email" in str(exc):
                raise EmailTaken() from None
            if "FOREIGN KEY" in str(exc):
                raise UnknownWorkspace(workspace_id) from None
            raise
        return user_id

    def create_user(self, workspace_id: str, email: str, password_hash: str) -> User:
        user = self.get_user(self._insert_user(workspace_id, email, password_hash))
        assert user is not None
        return user

    def get_user_by_email(self, email: str) -> User | None:
        if not storable(email):     # the unauthenticated login route: hostile text is "no such user", not an error
            return None
        return self._user(self._one("SELECT * FROM users WHERE email=?", (normalise_email(email),)))

    def get_user(self, user_id: str) -> User | None:
        return self._user(self._one("SELECT * FROM users WHERE id=?", (user_id,)))

    def list_users(self, workspace_id: str) -> list[User]:
        rows = self._all("SELECT * FROM users WHERE workspace_id=? ORDER BY rowid", (workspace_id,))
        return [u for u in map(self._user, rows) if u is not None]

    def set_password_hash(self, user_id: str, password_hash: str) -> bool:
        """Also retires the user's outstanding reset links: each is a bearer credential for the
        account, and one issued before this change must not be able to undo it."""
        with self._tx() as db:
            changed = db.execute("UPDATE users SET pw_hash=? WHERE id=?", (password_hash, user_id)).rowcount == 1
            db.execute("DELETE FROM password_resets WHERE user_id=?", (user_id,))
        return changed

    def touch_login(self, user_id: str) -> None:
        self._run("UPDATE users SET last_login_at=? WHERE id=?", (_iso(self._now()), user_id))

    def sign_up(self, email: str, password_hash: str, *, invite_token: str | None = None,
                workspace_name: str = "", terms_version: str = "") -> tuple[User, Workspace]:
        """Invite → workspace → user → terms, as ONE transaction. Done step by step from outside, a
        sign-up that fails on a taken e-mail would already have burned its single-use invite.
        ``invite_token=None`` is self-serve sign-up; the caller checks ``PHIUTO_SIGNUP=open`` first.
        Raises :class:`InviteInvalid` or :class:`EmailTaken`; either leaves the database untouched."""
        with self._tx():
            invite = self._take_invite(invite_token) if invite_token is not None else None
            if invite_token is not None and invite is None:
                raise InviteInvalid()
            if invite is not None and invite.workspace_id:
                ws_id, created = invite.workspace_id, False
            else:
                name = (invite.workspace_name if invite else "") or workspace_name
                ws_id, created = self._insert_workspace(name, ""), True
                if invite is not None:
                    # the used invitation now belongs to the workspace it created, so deleting that
                    # workspace takes it — and the workspace name it carries — with it
                    self._run("UPDATE invites SET workspace_id=? WHERE token_hash=?", (ws_id, invite.token_hash))
            workspace = self.get_workspace(ws_id)
            if workspace is None or not workspace.active:
                raise InviteInvalid()
            user_id = self._insert_user(ws_id, email, password_hash)
            if terms_version and (created or workspace.terms_version != terms_version):
                self.accept_terms(ws_id, terms_version)
            self.audit(ws_id, user_id, "user.signed_up",
                       {"invited": invite is not None, "workspace_created": created, "terms_version": terms_version})
        user, workspace = self.get_user(user_id), self.get_workspace(ws_id)
        assert user is not None and workspace is not None
        return user, workspace

    # -- sessions
    @staticmethod
    def _session(row: sqlite3.Row) -> Session:
        return Session(token_hash=row["token_hash"], user_id=row["user_id"], created_at=row["created_at"],
                       expires_at=row["expires_at"], last_seen_at=row["last_seen_at"])

    def create_session(self, user_id: str, days: int) -> str:
        raw_token = secrets.token_urlsafe(32)
        now = self._now()
        lifetime = timedelta(days=min(max(1, days), MAX_SESSION_DAYS))
        if self._session_max is not None:
            lifetime = min(lifetime, self._session_max)
        self._run("INSERT INTO sessions(token_hash,user_id,created_at,expires_at,last_seen_at) VALUES(?,?,?,?,?)",
                  (self._token_hash(raw_token), user_id, _iso(now), _iso(now + lifetime), _iso(now)))
        return raw_token

    def get_session(self, raw_token: str | None) -> tuple[Session, User, Workspace] | None:
        """The signed-in user for a cookie value, or ``None``. Expired rows are deleted on sight; a
        disabled workspace is refused without saying so. Each use slides the expiry forward by the
        session's own lifetime (``expires_at - last_seen_at``, which sliding keeps constant)."""
        if not self._usable(raw_token):
            return None
        token_hash = self._token_hash(raw_token or "")
        with self._lock:
            row = self._db.execute("SELECT * FROM sessions WHERE token_hash=?", (token_hash,)).fetchone()
            if row is None:
                return None
            now, expires, seen = self._now(), _parse(row["expires_at"]), _parse(row["last_seen_at"])
            # the absolute lifetime counts from created_at, which no use of the session ever moves
            dies = _parse(row["created_at"]) + self._session_max if self._session_max is not None else None
            if now >= expires or (dies is not None and now >= dies):
                self._db.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))
                return None
            user = self.get_user(row["user_id"])
            workspace = self.get_workspace(user.workspace_id) if user else None
            if user is None or workspace is None or not workspace.active:
                return None
            if now - seen >= _SLIDE_EVERY:
                slid = now + (expires - seen)
                if dies is not None:
                    slid = min(slid, dies)      # sliding never carries a session past its absolute end
                self._db.execute("UPDATE sessions SET last_seen_at=?, expires_at=? WHERE token_hash=?",
                                 (_iso(now), _iso(slid), token_hash))
                row = self._db.execute("SELECT * FROM sessions WHERE token_hash=?", (token_hash,)).fetchone()
            return self._session(row), user, workspace

    def delete_session(self, raw_token: str | None) -> bool:
        if not self._usable(raw_token):
            return False
        return self._run("DELETE FROM sessions WHERE token_hash=?", (self._token_hash(raw_token or ""),)) == 1

    def delete_other_sessions(self, user_id: str, keep_raw_token: str | None = None) -> int:
        """After a password change: every session of the user except the one that made the change.
        With no token to keep (an operator reset) the user is signed out everywhere."""
        keep = self._token_hash(keep_raw_token) if keep_raw_token and self._usable(keep_raw_token) else ""
        return self._run("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (user_id, keep))

    def purge_expired(self) -> int:
        """Housekeeping for the daily sweep: sessions, invites and reset links past their expiry — and a booking page
        whose scout has no row any more (a link set in the moment its scout was being removed): no lookup could ever
        open it (:meth:`booking_page`), and it is not kept either. A booking page has no end of its own (K1f): the
        pages of a scout go with its row (:meth:`remove_public_run`), whatever the retention is by then."""
        now = _iso(self._now())
        with self._tx() as db:
            expired = sum(db.execute(f"DELETE FROM {table} WHERE expires_at<=?", (now,)).rowcount
                          for table in ("sessions", "invites", "password_resets"))
            return expired + db.execute("DELETE FROM booking_tokens WHERE run_id NOT IN "
                                        "(SELECT run_id FROM public_runs)").rowcount

    # -- invites: minted by the operator CLI, one use, stored hashed
    @staticmethod
    def _invite(row: sqlite3.Row | None) -> Invite | None:
        if row is None:
            return None
        return Invite(token_hash=row["token_hash"], workspace_id=row["workspace_id"],
                      workspace_name=row["workspace_name"], created_at=row["created_at"],
                      expires_at=row["expires_at"], used_at=row["used_at"])

    def create_invite(self, workspace_id: str | None = None, workspace_name: str = "",
                      ttl_hours: float = INVITE_TTL_HOURS) -> str:
        if workspace_id is not None and self.get_workspace(workspace_id) is None:
            raise UnknownWorkspace(workspace_id)
        raw_token = secrets.token_urlsafe(32)
        now = self._now()
        self._run("INSERT INTO invites(token_hash,workspace_id,workspace_name,created_at,expires_at) "
                  "VALUES(?,?,?,?,?)",
                  (self._token_hash(raw_token), workspace_id, workspace_name.strip(), _iso(now),
                   _iso(now + timedelta(hours=max(0.0, ttl_hours)))))
        return raw_token

    def peek_invite(self, raw_token: str | None) -> Invite | None:
        """The invite if it could still be accepted right now — without using it."""
        if not self._usable(raw_token):
            return None
        row = self._one("SELECT * FROM invites WHERE token_hash=? AND used_at IS NULL AND expires_at>?",
                        (self._token_hash(raw_token or ""), _iso(self._now())))
        return self._invite(row)

    def _take_invite(self, raw_token: str | None) -> Invite | None:
        if not self._usable(raw_token):
            return None
        token_hash, now = self._token_hash(raw_token or ""), _iso(self._now())
        # the UPDATE is the claim: of two racing attempts exactly one sees rowcount == 1
        claimed = self._run("UPDATE invites SET used_at=? WHERE token_hash=? AND used_at IS NULL AND expires_at>?",
                            (now, token_hash, now)) == 1
        if not claimed:
            return None
        return self._invite(self._one("SELECT * FROM invites WHERE token_hash=?", (token_hash,)))

    def consume_invite(self, raw_token: str | None) -> Invite | None:
        """Single use and atomic. Prefer :meth:`sign_up`, which consumes the invite and creates the
        account in one transaction."""
        with self._lock:
            return self._take_invite(raw_token)

    # -- password reset: an operator-issued link, because no e-mail is ever sent (spec §5.1)
    def create_reset(self, user_id: str, ttl_hours: float = RESET_TTL_HOURS) -> str:
        """At most one live link per user: issuing a new one retires the earlier ones (the usual
        reason for a second link is that the first went to the wrong place)."""
        raw_token = secrets.token_urlsafe(32)
        now = self._now()
        with self._tx() as db:
            db.execute("DELETE FROM password_resets WHERE user_id=?", (user_id,))
            db.execute("INSERT INTO password_resets(token_hash,user_id,created_at,expires_at) VALUES(?,?,?,?)",
                       (self._token_hash(raw_token), user_id, _iso(now),
                        _iso(now + timedelta(hours=max(0.0, ttl_hours)))))
        return raw_token

    def peek_reset(self, raw_token: str | None) -> User | None:
        if not self._usable(raw_token):
            return None
        row = self._one("SELECT user_id FROM password_resets WHERE token_hash=? AND used_at IS NULL AND expires_at>?",
                        (self._token_hash(raw_token or ""), _iso(self._now())))
        return self.get_user(row["user_id"]) if row else None

    def consume_reset(self, raw_token: str | None, password_hash: str) -> User | None:
        """Single use: sets the new hash, signs the user out everywhere and retires every other reset
        link of theirs — or does nothing."""
        if not self._usable(raw_token):
            return None
        token_hash, now = self._token_hash(raw_token or ""), _iso(self._now())
        with self._tx() as db:
            claimed = db.execute("UPDATE password_resets SET used_at=? WHERE token_hash=? AND used_at IS NULL "
                                 "AND expires_at>?", (now, token_hash, now)).rowcount == 1
            if not claimed:
                return None
            user_id = db.execute("SELECT user_id FROM password_resets WHERE token_hash=?", (token_hash,)).fetchone()[0]
            db.execute("UPDATE users SET pw_hash=? WHERE id=?", (password_hash, user_id))
            db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            db.execute("DELETE FROM password_resets WHERE user_id=?", (user_id,))
        return self.get_user(user_id)

    # -- audit: identifiers and counts, never a person's values
    def audit(self, workspace_id: str | None, actor: str, action: str, detail: dict[str, Any] | None = None) -> None:
        # Scrubbed as the last line of defence; a secret has no business in here in the first place.
        # Values first, THEN serialised (see _scrubbed). ASCII-only JSON, so that no string a client
        # managed to get into a detail — a lone surrogate included — can make this INSERT fail.
        blob = json.dumps(_scrubbed(detail or {}), ensure_ascii=True)
        self._run("INSERT INTO audit(ts,workspace_id,actor,action,detail_json) VALUES(?,?,?,?,?)",
                  (_iso(self._now()), workspace_id or "", actor, action, blob))

    @staticmethod
    def _detail(blob: str) -> dict[str, Any]:
        # one row nobody can parse must not take the operator's whole cross-workspace listing down
        try:
            detail = json.loads(blob)
        except ValueError:
            return {"unparseable": True}
        return detail if isinstance(detail, dict) else {"unparseable": True}

    def recent_audit(self, workspace_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        """Newest first. ``workspace_id=None`` reads across workspaces — operator use only."""
        where, args = ("WHERE workspace_id=?", (workspace_id,)) if workspace_id is not None else ("", ())
        rows = self._all(f"SELECT ts,workspace_id,actor,action,detail_json FROM audit {where} "
                         "ORDER BY rowid DESC LIMIT ?", (*args, max(1, limit)))
        return [{"ts": r["ts"], "workspace_id": r["workspace_id"], "actor": r["actor"], "action": r["action"],
                 "detail": self._detail(r["detail_json"])} for r in rows]

    # -- the global erasure index (identity/12:349): peppered hashes, reaching every workspace,
    # each attributed to the workspace that asked so the operator can see and lift it.
    # The hash itself is computed in ONE place, ``Store._person_hash``, from the pepper below — a
    # second implementation here could drift, and a drifted hash is a person collected again.
    def erasure_pepper(self) -> str:
        if self._secret:
            return erasure_pepper_for(self._secret)
        return self._local_pepper("erasure_pepper")

    def add_erasure_hash(self, h: str, workspace_id: str = "") -> None:
        """Suppress one person in EVERY workspace, and record who asked and when.

        The reach is deliberate: somebody who asked one client to forget them should not be
        collected again by the next client (``identity/12:349``). The attribution is what keeps
        that from being a way for one workspace to blank another's results unaccountably — with it
        the operator can see which client filed a suppression (:meth:`list_erasures`) and lift it
        (:meth:`remove_erasure_hash`). ``workspace_id`` is empty for the operator's ``admin erase``,
        which belongs to no workspace.

        ``INSERT OR IGNORE``, so the row keeps the FIRST asker: a second workspace erasing the same
        person must not be able to take the attribution of an existing suppression over."""
        self._run("INSERT OR IGNORE INTO erasure_global(hash,created_at,workspace_id) VALUES(?,?,?)",
                  (h, _iso(self._now()), workspace_id or ""))

    def is_erased_hash(self, h: str) -> bool:
        return self._one("SELECT 1 FROM erasure_global WHERE hash=?", (h,)) is not None

    def erased_among(self, hashes: Sequence[str]) -> set[str]:
        """``is_erased_hash`` for many at once: what a run writes about a company spells names by the thousand."""
        marks = ",".join("?" * len(hashes))
        return {r["hash"] for r in self._all(f"SELECT hash FROM erasure_global WHERE hash IN ({marks})", tuple(hashes))}

    def list_erasures(self, workspace_id: str | None = None, limit: int = 100) -> list[dict[str, str]]:
        """What the index suppresses, who asked and when — newest first, operator use. The record
        that was missing while the index held a hash and a timestamp and nothing else.
        ``workspace_id=""`` selects the operator's own; ``None`` reads across workspaces.

        The hashes name nobody: they are peppered, and the pepper is derived, never stored here."""
        where, args = ("AND workspace_id=?", (workspace_id,)) if workspace_id is not None else ("", ())
        # "at:" entries say only where somebody was erased (``Store.company_entries``): they suppress nobody
        rows = self._all(f"SELECT hash,created_at,workspace_id FROM erasure_global WHERE hash NOT LIKE 'at:%' {where} "
                         "ORDER BY rowid DESC LIMIT ?", (*args, max(1, limit)))
        return [{"hash": r["hash"], "created_at": r["created_at"], "workspace_id": r["workspace_id"]} for r in rows]

    def erasure_source(self, h: str) -> str | None:
        """The workspace that filed this suppression (``""`` for the operator), or ``None`` when the
        hash is not in the index."""
        row = self._one("SELECT workspace_id FROM erasure_global WHERE hash=?", (h,))
        return str(row["workspace_id"]) if row is not None else None

    def remove_erasure_hash(self, h: str, *, actor: str = "operator") -> bool:
        """Lift one suppression — the reversal the index had no path for. ``True`` when a hash was
        suppressing collection and no longer is.

        Only the index entry goes: what was already tombstoned in a workspace stays tombstoned, and
        each workspace's own ``erasure_index`` still holds the person. This unblocks *re-collection*
        in the workspaces that never filed it, which is the harm an unaccountable insertion does.

        The audit row is the record that the suppression was lifted, by whom, and whose it was; it
        is written against the workspace the row was attributed to, so a client's own audit shows
        what happened to their request. The hash is peppered and names nobody."""
        row = self._one("SELECT workspace_id,created_at FROM erasure_global WHERE hash=?", (h,))
        if row is None:
            return False
        removed = self._run("DELETE FROM erasure_global WHERE hash=?", (h,)) == 1
        if removed:
            self.audit(str(row["workspace_id"]), actor, "erasure.removed",
                       {"hash": h, "erased_at": str(row["created_at"])})
            self._checkpoint()      # as with a deleted account: gone from the file, not only from the rows
        return removed

    # -- public mode: which scout a share token opens, and what each run reserved and cost (Ruling 3:
    # nothing else). A token that is not 32 lowercase hex characters never reaches SQL: every such miss
    # answers exactly as an unknown token does, so a route can answer them all with one 404.
    def add_public_run(self, run_id: str, workspace_id: str) -> tuple[str, str]:
        """Mint an anonymous scout's handle — ``(token, delete_token)``, 128 random bits each — and keep only
        their SHA-256. The raw pair is returned this once and never stored, logged or audited: lost, a
        scout cannot be opened again, and retention removes it regardless (Ruling 16 REVISED)."""
        token, delete_token = secrets.token_hex(16), secrets.token_hex(16)
        self._run("INSERT INTO public_runs(token_sha256,delete_sha256,run_id,workspace_id,created_at) "
                  "VALUES(?,?,?,?,?)", (_sha256(token), _sha256(delete_token), run_id, workspace_id,
                                        _iso(self._now())))
        return token, delete_token

    def public_run(self, token: str, *, started_since: str = "") -> tuple[str, str] | None:
        """``(run_id, workspace_id)`` of the scout a share token opens, or ``None`` — for a malformed token, one
        never issued, a prefix of one, and one whose scout was deleted, alike. ``started_since`` (UTC, whole seconds,
        as :meth:`public_runs_older_than` takes its cutoff): a scout started before it is ``None`` too — past its
        retention, whether or not a sweep has removed it yet."""
        if not is_public_token(token):
            return None
        row = self._one("SELECT run_id,workspace_id FROM public_runs WHERE token_sha256=? AND created_at>=?",
                        (_sha256(token), started_since))
        return (str(row["run_id"]), str(row["workspace_id"])) if row is not None else None

    def public_delete_allowed(self, token: str, delete_token: str) -> bool:
        """Whether ``delete_token`` is the one minted with ``token`` — compared in constant time. The share
        token alone reads a scout; only the browser that started it holds the delete token."""
        if not (is_public_token(token) and is_public_token(delete_token)):
            return False
        row = self._one("SELECT delete_sha256 FROM public_runs WHERE token_sha256=?", (_sha256(token),))
        return row is not None and hmac.compare_digest(str(row["delete_sha256"]), _sha256(delete_token))

    def delete_public_run_row(self, token: str) -> bool:
        if not is_public_token(token):
            return False
        return self._run("DELETE FROM public_runs WHERE token_sha256=?", (_sha256(token),)) == 1

    def remove_public_run(self, run_id: str, workspace_id: str, *, actor: str, reason: str) -> bool:
        """An anonymous scout's handle row and its ``public_run.deleted`` audit row (ids only), in ONE transaction
        (audit, B1c review R1): the two were separate autocommit statements, so a failed record left a scout gone
        with nothing a restored backup could be checked against. Now neither or both: an error rolls the row back
        and is raised, and the next attempt finds the scout by its row. ``True`` when a row was deleted; the record
        is written either way — a takedown of what a restore brought back without its row is still a deletion.
        For whatever holds no token: every removal goes through ``tenancy.finish_scout_removal``. The scout's booking
        pages go in the same transaction (K1): none may outlive its scout."""
        with self._tx():
            removed = self._run("DELETE FROM public_runs WHERE run_id=?", (run_id,)) == 1
            self._run("DELETE FROM booking_tokens WHERE run_id=?", (run_id,))
            self.audit(workspace_id, actor, PUBLIC_DELETED, {"run_id": run_id, "reason": reason})
        return removed

    def public_run_started(self, run_id: str) -> str | None:
        """When the scout of this engine run id was started (the handle row's ``created_at``), or ``None`` when it has no
        row (removed)."""
        row = self._one("SELECT created_at FROM public_runs WHERE run_id=?", (run_id,))
        return str(row["created_at"]) if row is not None else None

    def add_booking_tokens(self, run_id: str, ws_id: str, tokens: Mapping[str, str]) -> int:
        """A scout's booking pages — ``tokens``: lead id → the page's token — kept as the SHA-256 of each token, for as
        long as the scout's row (:meth:`booking_page`, :meth:`remove_public_run`). ``INSERT OR IGNORE``: a page's token
        is derived, so setting the link again writes the same rows. Returns how many were new."""
        now = _iso(self._now())
        with self._tx() as db:
            return sum(db.execute("INSERT OR IGNORE INTO booking_tokens(token_hash,ws_id,run_id,lead_id,created_at) "
                                  "VALUES(?,?,?,?,?)", (_sha256(token), ws_id, run_id, lead_id, now)).rowcount
                       for lead_id, token in tokens.items() if is_public_token(token))

    def booking_page(self, token: str, *, started_since: str) -> tuple[str, str, str, str, str] | None:
        """``(ws_id, run_id, lead_id, started_at, share_sha256)`` of the booking page a token opens — ``started_at`` its
        scout's start, which the page's end is counted from, as the scout's own is; ``share_sha256`` its scout's share
        token as kept here, which is what the scout's own allowances are keyed by (``api.deps.scout_key``: a page's
        opens pay into its scout's reads, K1g M2) — or ``None``: a malformed token, one never issued or revoked, and
        one whose scout is gone or started before ``started_since`` (past its retention, as :meth:`public_run` reads
        it), alike. One condition, the scout's: a page lives exactly as long as its scout (K1f; K1 review M-6 — a page's
        own end, fixed when it was minted, outlived a retention the operator raised)."""
        if not is_public_token(token):
            return None
        row = self._one("SELECT b.ws_id,b.run_id,b.lead_id,p.created_at,p.token_sha256 FROM booking_tokens b JOIN "
                        "public_runs p ON p.run_id=b.run_id WHERE b.token_hash=? AND p.created_at>=?",
                        (_sha256(token), started_since))
        return (str(row["ws_id"]), str(row["run_id"]), str(row["lead_id"]), str(row["created_at"]),
                str(row["token_sha256"])) if row is not None else None

    def delete_booking_tokens(self, run_id: str) -> int:
        """Every booking page of a scout's run: the owner revoked its link — after its workspace rows went, so these
        already opened nothing (``publicplane.LocalPublicPlane.revoke_booking``, K1g LOW a)."""
        return self._run("DELETE FROM booking_tokens WHERE run_id=?", (run_id,))

    def public_workspace_ids(self) -> frozenset[str]:
        """Every workspace id a scout's handle row names — what the anonymous sweep asks before it removes a directory
        no row points to (``tenancy.Runs.sweep_public``), and what a backup leaves out (anonymous and disposable: kept 30
        days, and a copy would outlive the promise)."""
        return frozenset(str(row["workspace_id"]) for row in self._all("SELECT workspace_id FROM public_runs"))

    def public_workspace_of(self, run_id: str) -> str | None:
        """The workspace of the scout whose engine run id this is, or ``None`` — the operator's side only (``admin
        delete-scout <run id>``, ``admin reapply-deletions``): a run id opens nothing through any route."""
        row = self._one("SELECT workspace_id FROM public_runs WHERE run_id=?", (run_id,))
        return str(row["workspace_id"]) if row is not None else None

    def public_runs_stored(self) -> tuple[int, str]:
        """How many anonymous scouts are kept, and when the oldest started (``""`` when none) — ``admin status``."""
        row = self._one("SELECT count(*) AS n, COALESCE(MIN(created_at),'') AS oldest FROM public_runs")
        return (int(row["n"]), str(row["oldest"])) if row is not None else (0, "")

    def public_runs_older_than(self, cutoff_iso: str) -> list[tuple[str, str]]:
        """``(run_id, workspace_id)`` of every scout started before ``cutoff_iso`` (UTC, whole seconds,
        the shape every timestamp here has — so the TEXT comparison is a time comparison), oldest first."""
        rows = self._all("SELECT run_id,workspace_id FROM public_runs WHERE created_at<? ORDER BY created_at",
                         (cutoff_iso,))
        return [(str(r["run_id"]), str(r["workspace_id"])) for r in rows]

    def public_deletions_since(self, since_iso: str) -> list[dict[str, str]]:
        """Every anonymous scout deleted at or after ``since_iso`` — by its owner, by retention, by the operator —
        oldest first, as ``{workspace_id, run_id, ts, reason}``: what ``admin reapply-deletions`` replays after a
        backup is restored, so a restore cannot quietly bring back a deleted scout, and with it a link that
        works again (Ruling 39). Read from the ``public_run.deleted`` audit rows ``tenancy.finish_scout_removal``
        writes: ids only. ``since_iso`` is any ISO date or time; one without an offset is UTC (``ValueError`` for
        anything else). :func:`public_deletions_in` reads the same rows from another copy of this file."""
        return _deletions(self._all, since_iso)

    def _today(self) -> str:
        return self._now().astimezone(timezone.utc).date().isoformat()

    def reserve_spend(self, run_id: str, budget_eur: float) -> bool:
        """Count a run at its WHOLE budget against today (UTC) from the moment it starts, until
        :meth:`settle_spend` replaces that with what it really cost (HANDOFF §6): recorded only at its end,
        a crash forgot every run in flight and the day began again from what had settled. ``INSERT OR
        IGNORE`` — the first reservation of a run stands. ``True`` when this call wrote the row; ``ValueError``
        for a budget that is not a finite number of euros ≥ 0 (SQLite would store ``nan`` as NULL, and a
        ``nan`` in the day's sum compares false with the ceiling for the rest of the day)."""
        if not _is_euros(budget_eur):
            raise ValueError("A run's reservation must be a finite number of euros, 0 or more.")
        now = self._now().astimezone(timezone.utc)
        return self._run("INSERT OR IGNORE INTO run_spend(run_id,day,cost_eur,ts,settled) VALUES(?,?,?,?,0)",
                         (run_id, now.date().isoformat(), float(budget_eur), _iso(now))) == 1

    def settle_spend(self, run_id: str, cost_eur: float) -> bool:
        """Replace a run's reservation with what it really cost — above the reservation as well as below it: a
        meter can pass its ceiling by the one call that crossed it. Once: a second call changes nothing, so a
        supervisor that settles a run twice (a shutdown, then the task's own end) cannot count it twice. The
        row keeps the day it was reserved on. A cost that is not a finite number of euros ≥ 0 is not a cost:
        the whole reservation stays, as for a run whose cost nobody knows. ``True`` when this call settled
        the row."""
        if not _is_euros(cost_eur):
            return False
        return self._run("UPDATE run_spend SET cost_eur=?, settled=1 WHERE run_id=? AND settled=0",
                         (float(cost_eur), run_id)) == 1

    def spend_today(self) -> float:
        """Today's (UTC) spend as the daily ceiling counts it: every run reserved today, at what it cost if it
        has settled and at its whole budget if it has not — running, or cut short by a crash."""
        row = self._one("SELECT COALESCE(SUM(cost_eur),0.0) AS spent FROM run_spend WHERE day=?", (self._today(),))
        return float(row["spent"]) if row is not None else 0.0

    def spend_rows_today(self) -> list[dict[str, Any]]:
        """Today's rows of the spend ledger in the order they were reserved: ``{run_id, cost_eur, settled}``."""
        rows = self._all("SELECT run_id,cost_eur,settled FROM run_spend WHERE day=? ORDER BY rowid", (self._today(),))
        return [{"run_id": str(r["run_id"]), "cost_eur": float(r["cost_eur"]), "settled": bool(r["settled"])}
                for r in rows]

    # -- operations
    def ping(self) -> bool:
        row = self._one("SELECT 1")
        return row is not None and row[0] == 1

    def backup(self, dest: Path) -> Path:
        """A consistent copy through SQLite's online backup. Copying the *file* of a WAL database
        can yield an empty or torn one. The copy is integrity-checked before this returns."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Owner-only BEFORE SQLite opens it: sqlite3.connect() would create the file with the process
        # umask (0644), and the password hashes are in the first pages copied. The chmod covers a
        # file that was already there; both also hold when the copy fails half-way.
        os.close(os.open(dest, os.O_CREAT | os.O_WRONLY, 0o600))
        _owner_only(dest)
        target = sqlite3.connect(str(dest))
        try:
            with self._lock:
                self._db.backup(target)
            verdict = str(target.execute("PRAGMA integrity_check").fetchone()[0])
        finally:
            target.close()
            _owner_only(dest)
        if verdict != "ok":
            raise ControlError(f"The backup at {dest} failed its integrity check: {verdict}")
        return dest

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass   # a checkpoint blocked by another reader must not stop the shutdown
            self._db.close()


def _deletions(fetch: Callable[[str, tuple[Any, ...]], list[sqlite3.Row]], since_iso: str) -> list[dict[str, str]]:
    """The ``public_run.deleted`` audit rows at or after ``since_iso``, oldest first, as ``{workspace_id, run_id, ts,
    reason}`` — read through ``fetch``, so the live control plane and a copy of it answer the same way. A row whose
    detail names no run is skipped: it cannot be replayed."""
    moment = datetime.fromisoformat(since_iso)
    since = _iso(moment if moment.tzinfo is not None else moment.replace(tzinfo=timezone.utc))
    rows = fetch("SELECT ts,workspace_id,detail_json FROM audit WHERE action=? AND ts>=? ORDER BY rowid",
                 (PUBLIC_DELETED, since))
    found: list[dict[str, str]] = []
    for row in rows:
        detail = ControlPlane._detail(row["detail_json"])
        if isinstance(detail.get("run_id"), str) and detail["run_id"]:
            found.append({"workspace_id": str(row["workspace_id"]), "run_id": detail["run_id"],
                          "ts": str(row["ts"]), "reason": str(detail.get("reason", ""))})
    return found


def public_deletions_in(path: Path, since_iso: str) -> list[dict[str, str]]:
    """:meth:`ControlPlane.public_deletions_since`, read from ANOTHER copy of the control database — the one moved
    aside before a backup was restored over the live file (``admin reapply-deletions --from``), whose audit table
    still holds the deletions the restore undid. Opened read-only, and never migrated or written: it is the
    evidence. ``sqlite3.Error`` when it is not a control database this can read; ``ValueError`` for ``since_iso``
    as there."""
    if not path.is_file():
        raise sqlite3.OperationalError("no such file")
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        connection.row_factory = sqlite3.Row
        return _deletions(lambda sql, args: connection.execute(sql, args).fetchall(), since_iso)
    finally:
        connection.close()


def _owner_only(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass   # a filesystem without POSIX modes (a bind mount, Windows) — the volume's ACL is the control


# ── a workspace's own spend ledger: the day and month ceilings ──────────────────────────────────────────────────────
# The control plane's reserve-then-settle (:meth:`ControlPlane.reserve_spend`), kept in the workspace's own database
# (table ``workspace_spend``, ``tables.py``) so that local mode, which has no control plane, has it too. A run is
# counted at its whole budget from before its first step until it ends, so a crash cannot forget what was spent.


def reserve_workspace_spend(store: Store, run_id: str, budget_eur: float, now: datetime) -> bool:
    """Count a run at its whole budget on ``now``'s UTC day. The first reservation of a run stands."""
    if not _is_euros(budget_eur):
        raise ValueError("A run's reservation must be a finite number of euros, 0 or more.")
    at = now.astimezone(timezone.utc)
    return store.write("INSERT OR IGNORE INTO workspace_spend(run_id,day,cost_eur,ts,settled) VALUES(?,?,?,?,0)",
                       (run_id, at.date().isoformat(), float(budget_eur), _iso(at))) == 1


def settle_workspace_spend(store: Store, run_id: str, cost_eur: float) -> bool:
    """Replace a run's reservation with what it cost, once; it keeps the day it was reserved on. A figure that is not
    a cost leaves the reservation whole."""
    if not _is_euros(cost_eur):
        return False
    return store.write("UPDATE workspace_spend SET cost_eur=?, settled=1 WHERE run_id=? AND settled=0",
                       (float(cost_eur), run_id)) == 1


def workspace_run_cost(store: Store, run_id: str) -> float | None:
    """What the ledger counts a run at: what it was settled at, or its whole reservation while it has not been (a run
    that died may have spent all of it). ``None`` for a run it does not hold."""
    row = store.row("SELECT cost_eur FROM workspace_spend WHERE run_id=?", (run_id,))
    return float(row["cost_eur"]) if row is not None else None


def spend_window(store: Store, now: datetime) -> tuple[float, float]:
    """``(day_eur, month_eur)``: this workspace's reserved and settled spend on ``now``'s UTC day and in its UTC month,
    as the ceilings count it."""
    day = now.astimezone(timezone.utc).date().isoformat()
    row = store.row("SELECT COALESCE(SUM(CASE WHEN day=? THEN cost_eur END),0.0) AS today, "
                    "COALESCE(SUM(cost_eur),0.0) AS month FROM workspace_spend WHERE day>=? AND day<=?",
                    (day, day[:8] + "01", day[:8] + "31"))
    return (float(row["today"]), float(row["month"])) if row is not None else (0.0, 0.0)


def over_ceiling(store: Store, budget_eur: float, now: datetime, *, day_eur: float, month_eur: float) -> str:
    """Why a run with this budget may not start, or "" when it fits. A ceiling of 0 is no ceiling."""
    spent_day, spent_month = spend_window(store, now)
    for name, spent, ceiling, again in (("day", spent_day, day_eur, "tomorrow (UTC)"),
                                        ("month", spent_month, month_eur, "next month")):
        # a cent of float error must not refuse the run that fits the ceiling exactly
        if ceiling > 0 and spent + budget_eur > ceiling + 1e-9:
            left = max(0.0, ceiling - spent)
            return (f"This run's budget of €{budget_eur:.2f} is more than the €{left:.2f} left of this workspace's "
                    f"ceiling of €{ceiling:.2f} a {name} (€{spent:.2f} spent or reserved). Lower the budget, or start "
                    f"it {again}.")
    return ""
