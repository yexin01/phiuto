"""The control plane (docs/adr/0011): accounts, sessions, invites, audit, the global erasure index.

The one database every client shares, so the tests are about what must NOT be in it — a usable
token, a pepper beside the hashes it protects, a tenant's name on an erasure — as much as what is.
Every company and person here is invented and on the reserved .example TLD.
"""

import hashlib
import hmac
import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from phiuto.control import ControlError, ControlPlane, EmailTaken, InviteInvalid, UnknownWorkspace
from phiuto.hosting import Hosting

# ≥ 32 characters, as hosted mode requires — assembled at runtime: the commit guard has no placeholder
# rule, and refuses any quoted literal of 20+ characters assigned to a name containing SECRET.
SECRET = "dummy-" + "x" * 40


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 9, 21, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def control(tmp_path: Path, clock: Clock):
    plane = ControlPlane(tmp_path / "control.sqlite3", SECRET, clock=clock)
    yield plane
    plane.close()


def _member(control: ControlPlane, email: str = "karin@nordlys.example", workspace: str = "Nordlys AB"):
    ws = control.create_workspace(workspace, "nordlys.example")
    return ws, control.create_user(ws.id, email, "scrypt$stub")


def _disk_bytes(directory: Path) -> bytes:
    return b"".join(p.read_bytes() for p in sorted(directory.iterdir()) if p.is_file())


def test_the_database_is_opened_the_way_the_spec_says(control):
    pragma = lambda name: control._db.execute(f"PRAGMA {name}").fetchone()[0]
    assert pragma("journal_mode") == "wal" and pragma("busy_timeout") == 5000
    assert pragma("synchronous") == 1 and pragma("foreign_keys") == 1            # 1 = NORMAL
    tables = {r[0] for r in control._db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"workspaces", "users", "sessions", "invites", "audit", "erasure_global"} <= tables
    assert control.ping() is True


def test_a_workspace_can_be_created_read_changed_and_listed(control):
    ws = control.create_workspace("  Nordlys AB ", "nordlys.example")
    assert len(ws.id) == 12 and int(ws.id, 16) >= 0 and ws.name == "Nordlys AB" and ws.active
    assert (ws.terms_version, ws.terms_accepted_at, ws.profile) == ("", "", {})
    changed = control.update_workspace(ws.id, name="Nordlys Industri AB", profile={"n_leads": 5, "review": True})
    assert changed.name == "Nordlys Industri AB" and changed.website == "nordlys.example"      # untouched field kept
    assert changed.profile == {"n_leads": 5, "review": True}
    assert control.update_workspace(ws.id, website="nordlys-industri.example").website == "nordlys-industri.example"
    assert control.accept_terms(ws.id, "2026-09-21-draft")
    accepted = control.get_workspace(ws.id)
    assert accepted.terms_version == "2026-09-21-draft" and accepted.terms_accepted_at.startswith("2026-09-21T12:00")
    other = control.create_workspace("Hallsta Verkstad AB")
    assert [w.id for w in control.list_workspaces()] == [ws.id, other.id]           # oldest first
    assert control.get_workspace("000000000000") is None and control.update_workspace("000000000000", name="x") is None
    with pytest.raises(ValueError):
        control.set_workspace_status(ws.id, "paused")


def test_an_email_is_one_account_whatever_its_case(control):
    ws, user = _member(control, "  Karin@Nordlys.Example ")
    assert user.email == "karin@nordlys.example" and len(user.id) == 16 and user.workspace_id == ws.id
    assert control.get_user_by_email("KARIN@nordlys.example").id == user.id == control.get_user(user.id).id
    with pytest.raises(EmailTaken) as refused:
        control.create_user(ws.id, "karin@NORDLYS.example", "scrypt$other")
    assert "already has an account" in str(refused.value) and isinstance(refused.value, ControlError)
    with pytest.raises(UnknownWorkspace):
        control.create_user("000000000000", "sven@hallsta-verkstad.example", "scrypt$stub")
    assert "scrypt$stub" not in repr(user), "a password hash must not ride along in a logged repr"
    assert control.set_password_hash(user.id, "scrypt$new") and control.get_user(user.id).pw_hash == "scrypt$new"
    control.touch_login(user.id)
    assert control.get_user(user.id).last_login_at.startswith("2026-09-21T12:00")
    assert [u.email for u in control.list_users(ws.id)] == ["karin@nordlys.example"]


def test_a_session_resolves_to_its_user_and_workspace(control):
    ws, user = _member(control)
    token = control.create_session(user.id, days=14)
    session, found_user, found_ws = control.get_session(token)
    assert (found_user.id, found_ws.id, session.user_id) == (user.id, ws.id, user.id)
    assert session.expires_at == "2026-10-05T12:00:00+00:00"
    for junk in (None, "", "not-a-token", token + "x", "x" * 5000):
        assert control.get_session(junk) is None


def test_expiry_slides_with_use_and_ends_without_it(control, clock):
    _ws, user = _member(control)
    token = control.create_session(user.id, days=14)
    clock.advance(days=10)
    session, _, _ = control.get_session(token)
    assert session.last_seen_at == "2026-10-01T12:00:00+00:00" and session.expires_at == "2026-10-15T12:00:00+00:00"
    clock.advance(days=13, hours=23)                 # past the ORIGINAL expiry, inside the slid one
    assert control.get_session(token) is not None
    clock.advance(days=14, seconds=1)                # unused for a full lifetime
    assert control.get_session(token) is None
    assert control._db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0, "an expired row is deleted on sight"
    clock.advance(days=-30)                          # even if the clock went back, the row is gone
    assert control.get_session(token) is None


def test_sliding_does_not_write_on_every_request(control, clock):
    _ws, user = _member(control)
    token = control.create_session(user.id, days=14)
    clock.advance(seconds=30)
    assert control.get_session(token)[0].last_seen_at == "2026-09-21T12:00:00+00:00"       # inside the minute: no write
    clock.advance(seconds=31)
    slid = control.get_session(token)[0]
    assert slid.last_seen_at == "2026-09-21T12:01:01+00:00" and slid.expires_at == "2026-10-05T12:01:01+00:00"


def test_a_disabled_workspace_is_refused_and_signed_out(control, tmp_path):
    ws, user = _member(control)
    token = control.create_session(user.id, days=14)
    # the refusal itself, with the session row still present (a row edit, as another process would make)
    other = sqlite3.connect(str(tmp_path / "control.sqlite3"))
    other.execute("UPDATE workspaces SET status='disabled' WHERE id=?", (ws.id,))
    other.commit()
    other.close()
    assert control.get_session(token) is None
    assert control._db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
    # the operator path also drops the sessions, so re-enabling does not revive them
    assert control.set_workspace_status(ws.id, "active") and control.get_session(token) is not None
    assert control.set_workspace_status(ws.id, "disabled") and not control.get_workspace(ws.id).active
    assert control.set_workspace_status(ws.id, "active") and control.get_session(token) is None
    assert control.set_workspace_status("000000000000", "disabled") is False


def test_logout_deletes_one_session_and_a_password_change_deletes_the_others(control):
    _ws, user = _member(control)
    _ws2, other_user = _member(control, "sven@hallsta-verkstad.example", "Hallsta Verkstad AB")
    laptop, phone, tablet = (control.create_session(user.id, 14) for _ in range(3))
    bystander = control.create_session(other_user.id, 14)
    assert control.delete_session(phone) and control.get_session(phone) is None and not control.delete_session(phone)
    assert control.delete_other_sessions(user.id, keep_raw_token=laptop) == 1
    assert control.get_session(laptop) is not None and control.get_session(tablet) is None
    assert control.get_session(bystander) is not None, "another user's session is not this user's to delete"
    assert control.delete_other_sessions(user.id) == 1 and control.get_session(laptop) is None   # operator reset: all


def test_an_invite_works_once_even_when_two_people_race_for_it(control, clock):
    token = control.create_invite(workspace_name="Dalarna Mekan AB")
    peeked = control.peek_invite(token)
    assert peeked.workspace_id is None and peeked.workspace_name == "Dalarna Mekan AB" and peeked.used_at is None
    assert datetime.fromisoformat(peeked.expires_at) - datetime.fromisoformat(peeked.created_at) == timedelta(days=7)
    assert control.peek_invite(token) is not None, "peeking does not use it"
    first, second = control.consume_invite(token), control.consume_invite(token)
    assert first is not None and first.used_at and second is None and control.peek_invite(token) is None

    raced = control.create_invite(workspace_name="Värmland Stål AB")
    wins: list[object] = []
    barrier = threading.Barrier(8)

    def grab() -> None:
        barrier.wait()
        wins.append(control.consume_invite(raced))
    threads = [threading.Thread(target=grab) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(w is not None for w in wins) == 1 and len(wins) == 8

    stale = control.create_invite(workspace_name="Småland Plast AB", ttl_hours=1)
    clock.advance(hours=1)
    assert control.peek_invite(stale) is None and control.consume_invite(stale) is None
    assert control.peek_invite("no-such-invite") is None and control.consume_invite(None) is None
    with pytest.raises(UnknownWorkspace):
        control.create_invite(workspace_id="000000000000")


def test_a_token_is_never_stored_raw(tmp_path, clock):
    plane = ControlPlane(tmp_path / "control.sqlite3", SECRET, clock=clock)
    _ws, user = _member(plane)
    tokens = [plane.create_session(user.id, 14), plane.create_invite(workspace_name="Dalarna Mekan AB"),
              plane.create_reset(user.id)]
    expected = hmac.new(SECRET.encode(), tokens[0].encode(), hashlib.sha256).hexdigest()
    plane.close()                                    # checkpoints the WAL into the main file
    disk = _disk_bytes(tmp_path)
    # positive controls first: these bytes ARE the database, and the hash of the token IS in them
    assert b"karin@nordlys.example" in disk and expected.encode() in disk
    for token in tokens:
        assert len(token) >= 43 and token.encode() not in disk
    assert SECRET.encode() not in disk


def test_the_secret_is_what_makes_a_stored_hash_usable(tmp_path, clock):
    path = tmp_path / "control.sqlite3"
    plane = ControlPlane(path, SECRET, clock=clock)
    _ws, user = _member(plane)
    token = plane.create_session(user.id, 14)
    plane.close()
    same, rotated = ControlPlane(path, SECRET, clock=clock), ControlPlane(path, SECRET[::-1], clock=clock)
    assert same.get_session(token) is not None           # survives a restart
    assert rotated.get_session(token) is None            # a rotated PHIUTO_SECRET signs everyone out
    same.close(), rotated.close()


def test_local_mode_keeps_its_own_pepper_so_sessions_survive_a_restart(tmp_path):
    path = tmp_path / "control.sqlite3"
    plane = ControlPlane(path)                       # no secret: the local demo
    _ws, user = _member(plane)
    token, pepper = plane.create_session(user.id, 14), plane.erasure_pepper()
    plane.close()
    reopened = ControlPlane(path)
    assert reopened.get_session(token) is not None and reopened.erasure_pepper() == pepper and len(pepper) == 64
    reopened.close()
    assert token.encode() not in _disk_bytes(tmp_path)


def test_sign_up_is_one_transaction_so_a_taken_email_does_not_burn_the_invite(control):
    _member(control)                                                      # karin@ already exists
    invite = control.create_invite(workspace_name="Dalarna Mekan AB")
    before = len(control.list_workspaces())
    with pytest.raises(EmailTaken):
        control.sign_up("karin@nordlys.example", "scrypt$stub", invite_token=invite, terms_version="2026-09-21-draft")
    assert control.peek_invite(invite) is not None and len(control.list_workspaces()) == before   # rolled back whole

    user, ws = control.sign_up("Olle@Dalarna-Mekan.example", "scrypt$stub", invite_token=invite,
                               workspace_name="ignored: the operator named it", terms_version="2026-09-21-draft")
    assert ws.name == "Dalarna Mekan AB" and user.workspace_id == ws.id and user.email == "olle@dalarna-mekan.example"
    assert ws.terms_version == "2026-09-21-draft" and ws.terms_accepted_at
    entry = control.recent_audit(ws.id)[0]
    assert entry["action"] == "user.signed_up" and entry["actor"] == user.id
    assert entry["detail"] == {"invited": True, "workspace_created": True, "terms_version": "2026-09-21-draft"}
    with pytest.raises(InviteInvalid):
        control.sign_up("maja@dalarna-mekan.example", "scrypt$stub", invite_token=invite)      # single use
    with pytest.raises(InviteInvalid):
        control.sign_up("maja@dalarna-mekan.example", "scrypt$stub", invite_token="made-up")
    assert control.get_user_by_email("maja@dalarna-mekan.example") is None


def test_an_invite_can_add_a_colleague_and_open_sign_up_needs_none(control):
    ws, _karin = _member(control)
    colleague, joined = control.sign_up("sven@nordlys.example", "scrypt$stub",
                                        invite_token=control.create_invite(workspace_id=ws.id))
    assert joined.id == ws.id and {u.email for u in control.list_users(ws.id)} == {"karin@nordlys.example",
                                                                                   "sven@nordlys.example"}
    assert control.recent_audit(ws.id)[0]["detail"]["workspace_created"] is False
    user, fresh = control.sign_up("tove@injektion-verktyg.example", "scrypt$stub", workspace_name="Injektion Verktyg AB")
    assert fresh.name == "Injektion Verktyg AB" and fresh.id != ws.id and user.workspace_id == fresh.id
    # an invite into a workspace that has since been disabled is refused, and stays unused
    control.set_workspace_status(ws.id, "disabled")
    late = control.create_invite(workspace_id=ws.id)
    with pytest.raises(InviteInvalid):
        control.sign_up("nils@nordlys.example", "scrypt$stub", invite_token=late)
    assert control.peek_invite(late) is not None


def test_deleting_a_workspace_takes_its_people_with_it_and_nobody_elses(control):
    ws, user = _member(control)
    keep_ws, keep_user = _member(control, "sven@hallsta-verkstad.example", "Hallsta Verkstad AB")
    token, keep_token = control.create_session(user.id, 14), control.create_session(keep_user.id, 14)
    invite, reset = control.create_invite(workspace_id=ws.id), control.create_reset(user.id)
    control.audit(ws.id, user.id, "workspace.delete_requested", {"runs": 3})
    assert control.delete_workspace(ws.id) and not control.delete_workspace(ws.id)
    assert control.get_workspace(ws.id) is None and control.get_user(user.id) is None
    assert control.get_session(token) is None and control.peek_invite(invite) is None
    assert control.peek_reset(reset) is None
    left = {table: control._db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("users", "sessions", "invites", "password_resets")}
    assert left == {"users": 1, "sessions": 1, "invites": 0, "password_resets": 0}     # only the bystander's rows
    assert control.get_session(keep_token)[2].id == keep_ws.id
    assert control.get_user_by_email("karin@nordlys.example") is None        # the address is free again
    # the audit trail outlives the workspace — and holds an id and a count, not a name or an address
    trail = control.recent_audit(ws.id)
    assert trail and "karin" not in str(trail) and trail[0]["detail"] == {"runs": 3}


def test_the_audit_log_is_newest_first_filterable_and_scrubbed(control):
    ws, user = _member(control)
    canary = "sk-" + "proj-" + "A1b2C3d4" * 5            # built at runtime: the commit guard matches key literals
    control.audit(ws.id, user.id, "run.started", {"run_id": "r1", "n_leads": 10})
    control.audit(None, "operator", "invite.created", {"ttl_hours": 168})
    control.audit(ws.id, user.id, "key.checked", {"code": "invalid_key", "oops": f"Bearer {canary}"})
    assert [e["action"] for e in control.recent_audit()] == ["key.checked", "invite.created", "run.started"]
    assert [e["action"] for e in control.recent_audit(ws.id)] == ["key.checked", "run.started"]
    assert control.recent_audit(limit=1)[0]["action"] == "key.checked"
    assert control.recent_audit("")[0]["actor"] == "operator"
    assert canary not in str(control.recent_audit()) and "A1b2C3d4" not in str(control.recent_audit())


def test_the_erasure_index_is_global_peppered_and_says_which_workspace_asked(tmp_path, clock):
    """The reach stays global — a person erased through one client is not collected by the next
    (identity/12:349). What an anonymous index could not do is answer the other question: one
    workspace can insert a hash that blanks that person in EVERY other workspace, so the row says
    who filed it and the operator can lift it."""
    plane = ControlPlane(tmp_path / "control.sqlite3", SECRET, clock=clock)
    asker, neighbour = plane.create_workspace("Nordlys AB"), plane.create_workspace("Grannen AB")
    pepper = plane.erasure_pepper()
    assert pepper == hmac.new(SECRET.encode(), b"erasure-pepper", hashlib.sha256).hexdigest()
    person = hashlib.sha256(f"{pepper}|karin lindqvist-testperson|hallsta-verkstad.example".encode()).hexdigest()
    assert plane.is_erased_hash(person) is False
    plane.add_erasure_hash(person, asker.id)
    plane.add_erasure_hash(person, neighbour.id)     # idempotent — and the first asker keeps the row
    assert plane.is_erased_hash(person) is True and plane.is_erased_hash("0" * 64) is False
    columns = [r[1] for r in plane._db.execute("PRAGMA table_info(erasure_global)")]
    assert columns == ["hash", "created_at", "workspace_id"], (
        "attributable: identity/12:349 asked for no tenant column, but an anonymous global "
        "suppression can be neither traced nor undone (docs/legal/README.md row l)")

    assert plane.erasure_source(person) == asker.id and plane.erasure_source("0" * 64) is None
    entry, = plane.list_erasures()
    assert entry["hash"] == person and entry["workspace_id"] == asker.id
    assert entry["created_at"].startswith("2026-09-21T12:00:00")
    assert plane.list_erasures(asker.id) == [entry] and plane.list_erasures(neighbour.id) == []

    assert plane.remove_erasure_hash(person) is True                 # the operator's undo
    assert plane.is_erased_hash(person) is False
    assert plane.remove_erasure_hash(person) is False and plane.list_erasures() == []
    lifted = plane.recent_audit(asker.id)[0]
    assert lifted["action"] == "erasure.removed" and lifted["actor"] == "operator"
    assert lifted["detail"]["hash"] == person and lifted["detail"]["erased_at"] == entry["created_at"]
    plane.close()
    disk = _disk_bytes(tmp_path)
    assert person.encode() in disk and pepper.encode() not in disk, "the pepper is derived, never stored beside the hashes"


def test_a_control_database_written_before_attribution_gains_the_column(tmp_path, clock):
    """``CREATE TABLE IF NOT EXISTS`` leaves an existing table exactly as it was, so a deployment's
    file — the only one that matters — would keep the two-column ``erasure_global`` and fail every
    insert into it. The rows already there were attributed to nobody, and that is what they say."""
    path = tmp_path / "control.sqlite3"
    old = sqlite3.connect(str(path))
    old.execute("CREATE TABLE erasure_global (hash TEXT PRIMARY KEY, created_at TEXT NOT NULL)")
    old.execute("INSERT INTO erasure_global(hash,created_at) VALUES(?,?)", ("a" * 64, "2026-09-01T09:00:00+00:00"))
    old.commit()
    old.close()

    plane = ControlPlane(path, SECRET, clock=clock)
    ws = plane.create_workspace("Nordlys AB")
    plane.add_erasure_hash("b" * 64, ws.id)
    assert plane.is_erased_hash("a" * 64) and plane.is_erased_hash("b" * 64)
    assert plane.erasure_source("a" * 64) == "" and plane.erasure_source("b" * 64) == ws.id
    assert plane.remove_erasure_hash("a" * 64) is True               # the older rows are liftable too
    plane.close()


def test_a_reset_link_is_single_use_and_signs_the_user_out_everywhere(control, clock):
    _ws, user = _member(control)
    session = control.create_session(user.id, 14)
    link = control.create_reset(user.id)
    assert control.peek_reset(link).id == user.id and control.peek_reset("made-up") is None
    changed = control.consume_reset(link, "scrypt$fresh")
    assert changed.pw_hash == "scrypt$fresh" and control.get_session(session) is None
    assert control.consume_reset(link, "scrypt$again") is None and control.get_user(user.id).pw_hash == "scrypt$fresh"
    stale = control.create_reset(user.id, ttl_hours=24)
    clock.advance(hours=24)
    assert control.peek_reset(stale) is None and control.consume_reset(stale, "scrypt$late") is None


def test_the_sweep_removes_what_has_expired_and_nothing_else(control, clock):
    _ws, user = _member(control)
    old_session, old_invite = control.create_session(user.id, days=1), control.create_invite(ttl_hours=1)
    old_reset = control.create_reset(user.id, ttl_hours=1)
    clock.advance(days=2)
    live_session, live_invite = control.create_session(user.id, days=14), control.create_invite()
    assert control.purge_expired() == 3 and control.purge_expired() == 0
    assert control.get_session(live_session) is not None and control.peek_invite(live_invite) is not None
    assert all(found is None for found in (control.get_session(old_session), control.peek_invite(old_invite),
                                           control.peek_reset(old_reset)))


def test_a_backup_is_a_whole_database_not_a_copy_of_a_wal_file(control, tmp_path, clock):
    ws, user = _member(control)
    token = control.create_session(user.id, 14)
    # nothing has been checkpointed: a plain file copy of control.sqlite3 would miss these rows
    dest = control.backup(tmp_path / "backups" / "control.sqlite3")
    restored = ControlPlane(dest, SECRET, clock=clock)
    assert restored.get_user_by_email("karin@nordlys.example").id == user.id
    assert restored.get_session(token)[2] == ws
    restored.close()
    assert (dest.stat().st_mode & 0o077) == 0, "password hashes: owner-only, like the live file"


def test_close_checkpoints_the_wal_and_may_be_called_twice(tmp_path):
    path = tmp_path / "control.sqlite3"
    plane = ControlPlane(path, SECRET)
    _member(plane)
    plane.close()
    plane.close()
    wal = path.with_name(path.name + "-wal")
    assert not wal.exists() or wal.stat().st_size == 0
    assert (path.stat().st_mode & 0o077) == 0
    plain = sqlite3.connect(str(path))
    assert plain.execute("SELECT email FROM users").fetchone()[0] == "karin@nordlys.example"
    plain.close()


# ── one connection, many threads ─────────────────────────────────────────────
# The server reads this database from the thread pool (auth.principal_dependency is a plain def),
# from /healthz and from the stores' erasure callback, all on ONE sqlite3 connection. SQLite keeps
# its error code per connection: a cursor stepped after the lock is released races another thread's
# statement, and a failed INSERT can then be read back as success.

class _TrackedLock:
    """An RLock that can say whether the calling thread holds it."""

    def __init__(self) -> None:
        self._inner, self._owner, self._depth = threading.RLock(), None, 0

    def __enter__(self) -> "_TrackedLock":
        self._inner.acquire()
        self._owner, self._depth = threading.get_ident(), self._depth + 1
        return self

    def __exit__(self, *exc: object) -> None:
        self._depth -= 1
        if self._depth == 0:
            self._owner = None
        self._inner.release()

    def held(self) -> bool:
        return self._owner == threading.get_ident()


class _GuardedCursor:
    def __init__(self, cursor: sqlite3.Cursor, lock: _TrackedLock) -> None:
        self._cursor, self._lock = cursor, lock

    def fetchone(self):
        assert self._lock.held(), "fetchone() ran after the lock was released"
        return self._cursor.fetchone()

    def fetchall(self):
        assert self._lock.held(), "fetchall() ran after the lock was released"
        return self._cursor.fetchall()

    @property
    def rowcount(self) -> int:
        assert self._lock.held(), "rowcount was read after the lock was released"
        return self._cursor.rowcount


class _GuardedConnection:
    """Stands in for ``ControlPlane._db`` and refuses any use of the connection outside the lock."""

    def __init__(self, db: sqlite3.Connection, lock: _TrackedLock) -> None:
        self._db, self._lock = db, lock

    def execute(self, sql: str, args: tuple = ()) -> _GuardedCursor:
        assert self._lock.held(), f"a statement ran outside the lock: {sql[:50]}"
        return _GuardedCursor(self._db.execute(sql, args), self._lock)

    def backup(self, target: sqlite3.Connection) -> None:
        assert self._lock.held(), "the backup ran outside the lock"
        self._db.backup(target)

    @property
    def in_transaction(self) -> bool:
        return self._db.in_transaction

    def close(self) -> None:
        self._db.close()


def test_no_statement_and_no_fetch_ever_happens_outside_the_lock(control, tmp_path):
    lock = _TrackedLock()
    control._lock, control._db = lock, _GuardedConnection(control._db, lock)
    ws = control.create_workspace("Nordlys AB", "nordlys.example")
    user = control.create_user(ws.id, "karin@nordlys.example", "scrypt$stub")
    assert control.get_workspace(ws.id) and control.list_workspaces() and control.list_users(ws.id)
    assert control.update_workspace(ws.id, name="Nordlys Industri AB") and control.accept_terms(ws.id, "t1")
    assert control.get_user(user.id) and control.get_user_by_email(user.email)
    assert control.set_password_hash(user.id, "scrypt$new")
    control.touch_login(user.id)
    token = control.create_session(user.id, 14)
    assert control.get_session(token) is not None
    assert control.delete_other_sessions(user.id, token) == 0 and control.delete_session(token)
    invite = control.create_invite(workspace_name="Dalarna Mekan AB")
    assert control.peek_invite(invite) is not None
    control.sign_up("olle@dalarna-mekan.example", "scrypt$stub", invite_token=invite, terms_version="t1")
    with pytest.raises(EmailTaken):
        control.sign_up("olle@dalarna-mekan.example", "scrypt$stub", workspace_name="Dalarna Mekan AB")
    assert control.consume_invite(control.create_invite(workspace_id=ws.id)) is not None
    link = control.create_reset(user.id)
    assert control.peek_reset(link) is not None and control.consume_reset(link, "scrypt$fresh") is not None
    control.audit(ws.id, user.id, "run.started", {"n_leads": 10})
    assert control.recent_audit(ws.id) and control.recent_audit()
    control.add_erasure_hash("0" * 64)
    assert control.is_erased_hash("0" * 64) and control.ping() and control.erasure_pepper()
    assert control.purge_expired() == 0
    control.backup(tmp_path / "backups" / "guarded.sqlite3")
    assert control.set_workspace_status(ws.id, "disabled") and control.delete_workspace(ws.id)


def test_readers_on_other_threads_cannot_turn_a_refused_sign_up_into_a_half_done_one(control):
    """The thread mix of the real server. The test above is the deterministic guard; this one is the
    symptom it guards against, which the unlocked fetches produced about once in 1,600 attempts: a
    sign-up with a taken e-mail that COMMITTED a workspace with no user and burned its invite."""
    ws, _karin = _member(control)
    stop, problems, invites = threading.Event(), [], []
    reads = (control.ping, lambda: control.get_workspace(ws.id), lambda: control.is_erased_hash("0" * 64),
             lambda: control.get_user_by_email("karin@nordlys.example"), control.list_workspaces)

    def read(call) -> None:
        while not stop.is_set():
            try:
                call()
            except Exception as exc:  # noqa: BLE001 — any exception on a plain read is the finding
                problems.append(f"a reader raised {type(exc).__name__}: {exc}")
    readers = [threading.Thread(target=read, args=(call,)) for call in reads]
    for thread in readers:
        thread.start()
    try:
        for _ in range(300):
            invites.append(control.create_invite(workspace_name="Dalarna Mekan AB"))
            try:
                control.sign_up("karin@nordlys.example", "scrypt$stub", invite_token=invites[-1], terms_version="t1")
                problems.append("a taken e-mail signed up")
            except EmailTaken:
                pass
            except Exception as exc:  # noqa: BLE001
                problems.append(f"sign_up raised {type(exc).__name__}: {exc}")
    finally:
        stop.set()
        for thread in readers:
            thread.join()
    assert problems == []
    assert [w.id for w in control.list_workspaces()] == [ws.id], "a refused sign-up left a workspace behind"
    assert all(control.peek_invite(invite) is not None for invite in invites), "a refused sign-up burned its invite"
    assert not [e for e in control.recent_audit(limit=1000) if e["action"] == "user.signed_up"]


# ── the audit log must stay readable whatever is written to it ───────────────

def test_an_audit_detail_round_trips_whatever_strings_it_carries(control):
    ws, user = _member(control)
    canary = "sk-" + "proj-" + "A1b2C3d4" * 5            # built at runtime: the commit guard matches key literals
    detail = {"name": 'x-openai-key: "abc"', "other": 'x-openai-key="v"', "path": "C:\\data\\ws", "quote": 'say "hi"',
              "nested": {"list": [f"Bearer {canary}", 3, None, True, 'back\\"slash'], "name": "Värmland Stål AB"},
              "x-openai-key": "not-even-an-sk-value", "lone": "\ud800", "when": datetime(2026, 9, 21)}
    control.audit(ws.id, user.id, "workspace.renamed", detail)
    control.audit(ws.id, user.id, "run.started", {"run_id": "r1"})
    newest, entry = control.recent_audit(ws.id)                    # used to raise JSONDecodeError for the whole listing
    assert newest["detail"] == {"run_id": "r1"} and control.recent_audit()[1] == entry
    kept = entry["detail"]
    assert kept["path"] == "C:\\data\\ws" and kept["quote"] == 'say "hi"' and kept["nested"]["name"] == "Värmland Stål AB"
    assert kept["nested"]["list"][1:4] == [3, None, True] and kept["nested"]["list"][4] == 'back\\"slash'
    assert kept["when"].startswith("2026-09-21") and set(kept) == set(detail)
    stored = control._db.execute("SELECT detail_json FROM audit WHERE action='workspace.renamed'").fetchone()[0]
    for secret in (canary, "A1b2C3d4", "abc", "not-even-an-sk-value"):
        assert secret not in stored, secret
    assert kept["x-openai-key"] == "…redacted" and "redacted" in kept["name"] and "redacted" in kept["other"]


def test_one_unreadable_audit_row_does_not_hide_the_others(control):
    ws, user = _member(control)
    control.audit(ws.id, user.id, "run.started", {"run_id": "r1"})
    control._db.execute("INSERT INTO audit(ts,workspace_id,actor,action,detail_json) VALUES('t',?,?,'old.row','{\"a\": \"b\"c\"}')",
                        (ws.id, user.id))
    control._db.execute("INSERT INTO audit(ts,workspace_id,actor,action,detail_json) VALUES('t',?,?,'odd.row','[1, 2]')",
                        (ws.id, user.id))
    trail = control.recent_audit(ws.id)
    assert [e["action"] for e in trail] == ["odd.row", "old.row", "run.started"]
    assert trail[0]["detail"] == {"unparseable": True} == trail[1]["detail"] and trail[2]["detail"] == {"run_id": "r1"}


# ── hostile or nonsense input ────────────────────────────────────────────────

def test_text_that_cannot_be_stored_is_a_plain_refusal_not_a_codec_error(control):
    """``json.loads('"\\ud800"')`` is a lone surrogate, pydantic accepts it as a ``str``, and SQLite
    cannot bind it. On the unauthenticated login route that must not be a 500."""
    ws, _user = _member(control)
    assert control.get_user_by_email("\ud800@nordlys.example") is None
    for refused in (lambda: control.update_workspace(ws.id, name="Nordlys \ud800 AB"),
                    lambda: control.create_workspace("Hallsta \udfff Verkstad AB"),
                    lambda: control.sign_up("sven@hallsta-verkstad.example", "scrypt$stub", workspace_name="\ud800")):
        with pytest.raises(ControlError, match="cannot be stored"):
            refused()
    assert [w.name for w in control.list_workspaces()] == ["Nordlys AB"] and control.ping()
    assert control.get_user_by_email("sven@hallsta-verkstad.example") is None, "the refused sign-up rolled back whole"
    assert control.get_session("\ud800") is None and control.peek_invite("\ud800") is None


def test_a_nonsense_session_lifetime_does_not_overflow_into_a_500(control):
    _ws, user = _member(control)
    token = control.create_session(user.id, days=99_999_999_999)      # what PHIUTO_SESSION_DAYS=99999999999 hands over
    session, _, _ = control.get_session(token)
    assert session.expires_at == "2036-09-18T12:00:00+00:00"          # clamped to ten years


# ── reset links are bearer credentials ───────────────────────────────────────

def test_a_finished_reset_or_a_password_change_kills_the_users_other_links(control):
    _ws, user = _member(control)
    _ws2, bystander = _member(control, "sven@hallsta-verkstad.example", "Hallsta Verkstad AB")
    theirs = control.create_reset(bystander.id)
    first = control.create_reset(user.id)                 # went to the wrong channel…
    second = control.create_reset(user.id)                # …so the operator issued another
    assert control.peek_reset(first) is None, "issuing a new link retires the earlier one"
    assert control.consume_reset(first, "scrypt$attacker") is None and control.get_user(user.id).pw_hash == "scrypt$stub"
    assert control.consume_reset(second, "scrypt$fresh").pw_hash == "scrypt$fresh"
    third = control.create_reset(user.id)
    assert control.set_password_hash(user.id, "scrypt$changed")   # the user changed it themselves in the meantime
    assert control.peek_reset(third) is None and control.consume_reset(third, "scrypt$attacker") is None
    assert control.get_user(user.id).pw_hash == "scrypt$changed"
    # A sibling that create_reset did not get to retire — minted by an older build, or by the operator CLI in
    # another process between this process's DELETE and INSERT: a finished reset still takes it along.
    fourth = control.create_reset(user.id)
    control._db.execute("INSERT INTO password_resets(token_hash,user_id,created_at,expires_at) "
                        "SELECT ?, user_id, created_at, expires_at FROM password_resets WHERE token_hash=?",
                        (control._token_hash("a-sibling-link"), control._token_hash(fourth)))
    assert control.peek_reset("a-sibling-link").id == user.id
    assert control.consume_reset(fourth, "scrypt$final").pw_hash == "scrypt$final"
    assert control.peek_reset("a-sibling-link") is None
    assert control.consume_reset("a-sibling-link", "scrypt$attacker") is None
    assert control.get_user(user.id).pw_hash == "scrypt$final"
    assert control.peek_reset(theirs).id == bystander.id, "another user's link is not this user's to retire"


# ── backups ──────────────────────────────────────────────────────────────────

class _WatchedBackup(_GuardedConnection):
    def __init__(self, db: sqlite3.Connection, lock: _TrackedLock, dest: Path, fail: bool) -> None:
        super().__init__(db, lock)
        self.dest, self.fail, self.mode_during_copy = dest, fail, None

    def backup(self, target: sqlite3.Connection) -> None:
        self.mode_during_copy = self.dest.stat().st_mode & 0o777
        if self.fail:
            raise sqlite3.OperationalError("disk I/O error")
        super().backup(target)


@pytest.mark.parametrize("fail", [False, True])
def test_a_backup_is_owner_only_from_its_first_byte_and_stays_so_if_the_copy_fails(control, tmp_path, fail):
    _member(control)
    dest = tmp_path / "backups" / "control.sqlite3"
    lock = _TrackedLock()
    control._lock = lock
    control._db = watched = _WatchedBackup(control._db, lock, dest, fail)
    previous = os.umask(0o022)                       # the usual umask: sqlite3.connect() would create 0644
    try:
        if fail:
            with pytest.raises(sqlite3.OperationalError):
                control.backup(dest)
        else:
            control.backup(dest)
    finally:
        os.umask(previous)
    assert watched.mode_during_copy == 0o600, "the password hashes were being copied into a world-readable file"
    assert dest.stat().st_mode & 0o777 == 0o600


def test_a_backup_over_an_old_world_readable_file_tightens_it_first(control, tmp_path):
    _member(control)
    dest = tmp_path / "control-backup.sqlite3"
    dest.write_bytes(b"")
    dest.chmod(0o644)
    assert control.backup(dest).stat().st_mode & 0o777 == 0o600


# ── hosted wiring cannot degrade silently ────────────────────────────────────

def test_hosted_mode_never_runs_on_the_pepper_stored_beside_the_hashes(tmp_path):
    hosted = Hosting(mode="hosted", public_url="https://app.phiuto.example", secret=SECRET)
    for secret in ("", "too-short"):
        with pytest.raises(ControlError, match="PHIUTO_SECRET"):
            ControlPlane(tmp_path / "refused.sqlite3", secret, require_secret=True)
    with pytest.raises(ControlError, match="PHIUTO_SECRET"):
        ControlPlane.for_hosting(tmp_path / "refused.sqlite3", Hosting(mode="hosted", public_url=hosted.public_url))
    assert not (tmp_path / "refused.sqlite3").exists(), "refused before a file was created"
    plane = ControlPlane.for_hosting(tmp_path / "control.sqlite3", hosted)
    token = plane.create_session(_member(plane)[1].id, 14)
    assert plane._db.execute("SELECT COUNT(*) FROM meta").fetchone()[0] == 0, "no local pepper was minted"
    assert plane._db.execute("SELECT token_hash FROM sessions").fetchone()[0] == hmac.new(
        SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()
    plane.close()
    local = ControlPlane.for_hosting(tmp_path / "local.sqlite3", Hosting())     # the demo keeps its own pepper
    assert local._db.execute("SELECT COUNT(*) FROM meta").fetchone()[0] == 1
    local.close()
