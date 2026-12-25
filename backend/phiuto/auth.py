"""Who is asking, and may they — passwords, the session cookie, and the request guards.

``docs/adr/0011``: the hosted product is internet-facing, so every request resolves to a
:class:`Principal` and the workspace comes **from the session and only from the session** — no
route takes a workspace id. In local mode (``docs/adr/0009``) there is no login and the principal
is synthetic, which keeps one code path for both modes. Public mode (the v1.0 scout) has no
principal at all: no cookie is read, every route that needs one answers 404 ``public_mode``, and the
public routes (``api/public.py``) find a scout by its share token through the public plane
(``api/deps.scout_handle``) — never the local demo's synthetic principal, whose workspace is the data dir
itself. The scout's site is the one origin granted CORS (``csrf_problem``).

Everything here is a small function the HTTP layer (``server.py``, ``api/``) wires together; this module defines no route.
That keeps the rules testable without an app: the CSRF rule, the host rule, the header set and the
rate limiter are all plain functions of their inputs.

No dependency was available for any of it (``docs/adr/0008``; the manifest is frozen), so:

* passwords are ``hashlib.scrypt`` — memory-hard, in the standard library, parameters stored with
  the hash so they can be raised later without locking anyone out;
* the session is an opaque random token whose HMAC lives in ``control.sqlite3``. There is no signed
  cookie to forge and nothing to decrypt; signing a user out is deleting a row;
* **no e-mail is ever sent.** A mailed link is a second credential, and the address is only ever a
  login name here. Password reset is an operator-issued link (``python -m phiuto admin reset-link``).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import logging
import math
import secrets
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from starlette.responses import Response

from .control import MAX_SESSION_DAYS, ControlPlane, User, normalise_email, storable
from .hosting import Hosting

log = logging.getLogger(__name__)

# ── the principal ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Principal:
    user_id: str
    email: str
    workspace_id: str
    workspace_name: str
    local: bool = False


# Local mode's implicit workspace: its directory is the existing data dir, so var/phiuto.sqlite3 keeps working.
LOCAL_PRINCIPAL = Principal(user_id="local", email="", workspace_id="local", workspace_name="This machine", local=True)

# ── passwords ────────────────────────────────────────────────────────────────

_SCRYPT_LOG_N, _SCRYPT_R, _SCRYPT_P = 15, 8, 1      # 32 MiB and tens of milliseconds per guess
_SCRYPT_DKLEN, _SCRYPT_SALT_BYTES = 32, 16
_SCRYPT_MAXMEM = 64 * 1024 * 1024                   # also the ceiling a tampered stored hash can ask for
MIN_PASSWORD_CHARS, MAX_PASSWORD_CHARS = 10, 256
MAX_EMAIL_CHARS = 254


_UNUSABLE_TEXT = "That password contains characters that cannot be used. Choose another."


def _scrypt(password: str, salt: bytes, log_n: int, r: int, p: int, dklen: int) -> bytes:
    # surrogatepass: a lone surrogate (JSON "\ud800", which pydantic accepts as a str) must not turn
    # VERIFYING into a codec error that skips the hash — hostile input pays for its scrypt like any other
    return hashlib.scrypt(password.encode("utf-8", "surrogatepass"), salt=salt, n=2 ** log_n, r=r, p=p, dklen=dklen,
                          maxmem=_SCRYPT_MAXMEM)


def hash_password(password: str) -> str:
    """``scrypt$<log2 n>$<r>$<p>$<salt b64>$<hash b64>``. CPU- and memory-heavy by design: call it
    through :func:`hash_password_async` from a request handler. ``ValueError`` — with a sentence the
    client can be shown — for a password :func:`validate_password` would have refused."""
    if len(password) > MAX_PASSWORD_CHARS:      # verify_password refuses these, so hashing one would lock its owner out
        raise ValueError(f"That password is longer than {MAX_PASSWORD_CHARS} characters.")
    if not storable(password):                  # no keyboard types it; never mint a hash for it
        raise ValueError(_UNUSABLE_TEXT)
    salt = secrets.token_bytes(_SCRYPT_SALT_BYTES)
    digest = _scrypt(password, salt, _SCRYPT_LOG_N, _SCRYPT_R, _SCRYPT_P, _SCRYPT_DKLEN)
    return "$".join(["scrypt", str(_SCRYPT_LOG_N), str(_SCRYPT_R), str(_SCRYPT_P),
                     base64.b64encode(salt).decode(), base64.b64encode(digest).decode()])


def verify_password(password: str, stored: str) -> bool:
    """Constant-time on the digest, and ``False`` — never an exception — for a stored value that is
    malformed, truncated, or asks for more memory than :data:`_SCRYPT_MAXMEM`."""
    try:
        scheme, log_n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt" or len(password) > MAX_PASSWORD_CHARS:
            return False
        expected = base64.b64decode(digest_b64, validate=True)
        if len(expected) < 16:      # a one-byte "digest" would match one guess in 256
            return False
        actual = _scrypt(password, base64.b64decode(salt_b64, validate=True), int(log_n), int(r), int(p), len(expected))
        return hmac.compare_digest(actual, expected)
    except Exception:   # noqa: BLE001 — any parse, parameter or memory error is simply "does not match"
        return False


# What an unknown e-mail is verified against, so "no such account" costs the same scrypt as "wrong
# password". Computed at import (one hash) rather than written down: a literal would keep yesterday's
# parameters after they are raised, and the difference would be measurable.
DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


# ── hashing off the event loop, on a pool of its own ─────────────────────────

_HASH_WORKERS = 2       # × 32 MiB each: all that password hashing may cost the process at any one moment
_HASH_BACKLOG = 16      # running + queued; at tens of milliseconds a hash the last one waits about half a second
_BUSY_RETRY_S = 2


class SignInBusy(HTTPException):
    """429 with ``Retry-After``: password hashing is at its bound. An ``HTTPException`` so that it needs
    no wiring — raised inside a route it already is the right answer."""

    def __init__(self) -> None:
        super().__init__(429, "Phiuto is handling a lot of sign-ins right now. Try again in a few seconds.",
                         headers={"Retry-After": str(_BUSY_RETRY_S)})


class _HashPool:
    """Where scrypt runs. Deliberately not ``asyncio.to_thread``: that is the loop's default executor —
    ``min(32, cpus + 4)`` threads shared with document extraction and everything else that leaves the
    loop — and sign-in is unauthenticated. A burst of logins from many addresses (the per-address
    limit does not bound the total) would cost 32 MiB times every one of those threads and queue every
    other client's work behind it. Here at most ``workers`` hashes run, at most ``backlog`` are
    admitted, and the next one is refused at once instead of queueing without limit."""

    def __init__(self, workers: int, backlog: int) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max(1, workers), thread_name_prefix="scrypt")
        self._backlog, self._pending, self._lock = max(1, backlog), 0, threading.Lock()

    @property
    def pending(self) -> int:
        return self._pending

    def _done(self, _job: Future[Any] | None = None) -> None:
        with self._lock:
            self._pending -= 1

    async def run(self, fn: Callable[..., Any], *args: Any) -> Any:
        with self._lock:
            if self._pending >= self._backlog:
                raise SignInBusy()
            self._pending += 1
        try:
            job = self._executor.submit(fn, *args)
        except BaseException:
            self._done()
            raise
        # Counted down when the JOB ends, not when this await does: a client that hangs up cancels a
        # queued job (the callback fires at once) but cannot stop a running one, which keeps its 32 MiB.
        job.add_done_callback(self._done)
        return await asyncio.wrap_future(job)


_hash_pool = _HashPool(_HASH_WORKERS, _HASH_BACKLOG)


async def hash_password_async(password: str) -> str:
    """:func:`hash_password` on the bounded pool. Raises :class:`SignInBusy` (429) when it is full."""
    return await _hash_pool.run(hash_password, password)


async def verify_password_async(password: str, stored: str) -> bool:
    """:func:`verify_password` on the bounded pool. Raises :class:`SignInBusy` (429) when it is full."""
    return await _hash_pool.run(verify_password, password, stored)


async def authenticate(control: ControlPlane, email: str, password: str) -> User | None:
    """The user for a correct e-mail + password, else ``None`` — with no timing oracle: an unknown
    e-mail, and one no database could hold, still pays for one full scrypt against :data:`DUMMY_HASH`.
    Raises :class:`SignInBusy` (429) when hashing is at its bound — for a known and an unknown address alike."""
    user = control.get_user_by_email(email)      # None, not an error, for text SQLite cannot bind
    matches = await verify_password_async(password, user.pw_hash if user else DUMMY_HASH)
    return user if user is not None and matches else None


class ResetRefused(Exception):
    """Why a password reset did not happen, as a sentence for the person holding the link."""


_RESET_INVALID = ("This reset link is not valid: it was already used, has expired, or was mistyped. "
                  "Ask us for a new one.")


async def reset_password(control: ControlPlane, raw_token: str, new_password: str) -> User:
    """What consumes an operator-issued reset link (``python -m phiuto admin reset-link``; spec §5.1):
    sets the new password, signs the user out everywhere and retires the link with its siblings.
    The link is checked before the password is hashed, so a made-up token never costs a scrypt.
    Raises :class:`ResetRefused`, or :class:`SignInBusy` (429)."""
    user = control.peek_reset(raw_token)
    if user is None:
        raise ResetRefused(_RESET_INVALID)
    problem = validate_password(new_password, user.email)
    if problem:
        raise ResetRefused(problem)
    changed = control.consume_reset(raw_token, await hash_password_async(new_password))
    if changed is None:      # used or expired while the new password was being hashed
        raise ResetRefused(_RESET_INVALID)
    return changed


def validate_password(password: str, email: str = "") -> str | None:
    """A plain sentence describing the problem, or ``None``. Length is the only strength rule:
    composition rules push people towards ``Password1!`` and away from a long phrase."""
    if len(password) < MIN_PASSWORD_CHARS:
        return f"Choose a password of at least {MIN_PASSWORD_CHARS} characters. A short phrase works well."
    if len(password) > MAX_PASSWORD_CHARS:
        return f"That password is longer than {MAX_PASSWORD_CHARS} characters."
    if not storable(password):
        return _UNUSABLE_TEXT
    if email and normalise_email(password) == normalise_email(email):
        return "Your password cannot be your e-mail address."
    return None


def validate_email(email: str) -> str | None:
    """A plain sentence describing the problem, or ``None``. The address is a login name — nothing
    is ever sent to it — so this checks shape only and proves nothing about ownership."""
    address = normalise_email(email)
    local, at, domain = address.rpartition("@")
    labels = domain.split(".")
    shaped = (bool(at) and 0 < len(local) <= 64 and "@" not in local and len(labels) >= 2
              and all(label and not label.startswith("-") and not label.endswith("-") for label in labels))
    printable = address.isprintable() and not any(ch.isspace() or ch in "<>()[]\\,;:\"" for ch in address)
    if not shaped or not printable or len(address) > MAX_EMAIL_CHARS:
        return "That does not look like an e-mail address."
    return None


# ── rate limiting ────────────────────────────────────────────────────────────

# scope → (limit, per seconds): spec §5.2. The per-workspace daily run quota is ``Hosting.runs_per_day``.
RATE_LIMITS: dict[str, tuple[int, float]] = {
    "login.ip": (5, 60.0), "login.email": (10, 3600.0), "signup.ip": (5, 3600.0),
    "key_check.workspace": (10, 60.0), "upload.workspace": (30, 60.0), "run_start.workspace": (6, 60.0),
    "default.ip": (300, 60.0),
}


# Scopes added by the dated amendments to spec §5.1/§5.2 (2026-09-21). Kept beside RATE_LIMITS rather
# than inside it: that table is the spec's original list and a test pins it by equality.
#   login_any_ip.email — the per-e-mail cap that bounds a DISTRIBUTED guess. The 10/hour "login.email"
#                        bucket is keyed by e-mail + the caller's /64 and charged for failures only, so
#                        it can no longer lock a client out from somewhere else; this one still can, at
#                        a hundred failed guesses an hour, which is the price of bounding the guess.
#   reset.ip           — consuming an operator-issued reset link.
#   erase.workspace    — an erasure reads every cached page that could hold the name: seconds of CPU.
#   erase_daily.workspace — an erasure also writes to the GLOBAL index, which suppresses the person for
#                        every tenant. The entry names the workspace that filed it — a departure from
#                        identity/12:349 that lets the operator find and lift one (admin erasures |
#                        unerase) — but that is a remedy afterwards, not a limit: the buyers are gone
#                        from everyone's results until someone notices. So the cap stays. Six a minute
#                        is 8 640 a day with which one workspace could keep removing a competitor-client's
#                        buyers from everyone's results; a seller answering real requests files a few.
#   export.workspace   — the workspace export renders everything the workspace holds into one body
#                        (seconds of CPU, several copies of it in memory); nobody downloads it twice a minute.
AMENDED_RATE_LIMITS: dict[str, tuple[int, float]] = {
    "login_any_ip.email": (100, 3600.0), "reset.ip": (5, 3600.0), "erase.workspace": (6, 60.0),
    "erase_daily.workspace": (50, 86_400.0), "export.workspace": (2, 60.0),
    # a press of "Check on Google Maps" (api/places.py): the caps bound the money, this a script's pace
    "maps_check.workspace": (20, 60.0),
}


# Public mode's scopes (docs/superpowers/plans/2026-09-28-phiuto-v1-public-scout.md; ledger Ruling 3). Keyed
# by the caller's address — its /64 for IPv6, like every ``.ip`` scope — and held in memory only: no
# address and no hash of one is stored anywhere, so a restart forgets them, which errs towards letting
# people in. The daily € ceiling (tenancy.Runs._admit_public) is what bounds the spend; these bound one
# address's share of it.
#   run_start.ip       — anonymous scouts one address may start in an hour. The deployment's
#                        PHIUTO_RUNS_PER_IP_HOUR replaces the default, so rate_limit() refuses to
#                        answer for it without the deployment's Hosting; the value here is the default.
#   run_start_daily.ip — the same over a day (PHIUTO_RUNS_PER_IP_DAY).
#   public_erase.ip    — deleting a scout by its link: the workspace's whole directory, removed in a
#                        worker thread (tenancy.Runs.delete_public_run), which an anonymous caller triggers.
#   public_miss.ip     — every public 404: a malformed, unknown or deleted scout link, a wrong delete token.
#                        A share token is 128 bits, and this bounds each address's guessing all the same
#                        (docs/security/HANDOFF-v1-public-mode.md §3.2).
#   public_events.ip   — opening a scout's live event stream: a held connection and a poll loop each.
#   public_events.run  — the same per scout, however many addresses ask: a stream reconnects about every
#                        15 s, so 120 a minute is about ten people watching one shared link (ledger Ruling 66(g)).
#                        Keyed by the share token's hash, which _bucket_key hashes again: no working link is
#                        ever a key in this memory.
#   public_read.run    — projecting one scout's run view, however many addresses read it, keyed as above: each
#                        projection reads the whole scout through the name and contact nets (B2 review streams-01,
#                        access-1). Charged per projection, not per read (B2f review m-7): a finished scout is
#                        projected once and kept (api/projections.py), so its repeat reads cost nothing here and one
#                        holder of its link cannot spend this for every other viewer. Every read of a LIVE scout is a
#                        projection of its own: the site re-reads it about every six seconds a viewer, and once more
#                        after each lead, rejection, model, strategy or plan event, so 120 a minute is about ten
#                        people watching one live link — as many as public_events.run lets watch it (ledger Ruling
#                        101). PHIUTO_PUBLIC_READS_PER_MINUTE replaces the default.
#   public_export.run  — downloading one scout as json, csv or html, apart from its reads: each is a rendering of
#                        the whole scout.
#   public_sources.run — a page of one scout's provenance record (/sources), keyed as above: up to 200 rows through
#                        the name net, on the projections' two threads, which a few addresses paging one scout could
#                        otherwise hold ahead of every run view (B2f review m-12). The site pages a live scout about
#                        every four seconds a viewer (about eight viewers), and a finished one's once per viewer.
#   public_feedback.run — the owner's marks on one scout's companies, keyed as above: each is a row in the scout's own
#                        workspace and a read of its result. Only the delete token's holder gets this far.
# Booking links (K1, ledger Ruling 77); a guessed page token costs public_miss.ip like a guessed share token:
#   book_view.ip       — opening booking pages: each marks its page opened and reads its scout's kept projection
#                        (a projection it has to make is charged to its scout's public_read.run as well; K1g M2).
#   book_report.ip     — bookings one address reports, whatever the page, junk included.
#   book_report.page   — reports to ONE page, whoever sends them — the per-token cap: a report is unverified and
#                        counted, so this bounds how far one leaked page link can be replayed. Charged only for a
#                        report the page takes (K1g M2; audit BK-M2: charged before the body was read, five junk reports
#                        an hour from anywhere shut the page to its prospect's real one). Keyed by the page token's
#                        hash, which _bucket_key hashes again, as ".run" keys are.
#   booking_owner.ip   — an owner setting or revoking a scout's link: each writes a page per lead to the workspace
#                        and to the shared control plane.
#   booking_verify.ip  — an owner's verification calls: each asks Calendly up to booking.MAX_VERIFY times.
#   booking_verify.run — the same per scout, whatever the address (K1g M3; audit BK-M3: rotating addresses, one scout's
#                        owner had six checks an hour from each). Keyed by the share token's hash, as ".run" keys are.
#   booking_verify.calls — every call to Calendly, all owners together, one key: the minute's budget of calls the
#                        service makes there (K1g M3; audit BK-M3: fifteen addresses reached Calendly 246 times in 25 s
#                        and starved every honest owner). PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN replaces the default.
# Every one of them EVICTS its oldest bucket when full rather than refusing new keys (RateLimiter).
PUBLIC_RATE_LIMITS: dict[str, tuple[int, float]] = {
    "run_start.ip": (5, 3600.0), "run_start_daily.ip": (20, 86_400.0), "public_erase.ip": (10, 3600.0),
    "public_miss.ip": (30, 600.0), "public_events.ip": (20, 60.0), "public_events.run": (120, 60.0),
    "public_read.run": (120, 60.0), "public_export.run": (20, 60.0), "public_sources.run": (120, 60.0),
    "public_feedback.run": (60, 600.0),
    "book_view.ip": (60, 60.0), "book_report.ip": (10, 3600.0), "book_report.page": (5, 3600.0),
    "booking_owner.ip": (30, 3600.0), "booking_verify.ip": (6, 3600.0), "booking_verify.run": (6, 3600.0),
    "booking_verify.calls": (60, 60.0),
}
# The scopes that forget their oldest bucket when full, instead of refusing new keys (RateLimiter). Sign-up and
# password reset are among them: each takes a 256-bit invitation or reset token, so a fresh allowance buys no guess,
# while refusing would close both to every new address. The sign-in scopes are not.
_EVICT_WHEN_FULL = frozenset(PUBLIC_RATE_LIMITS) | {"signup.ip", "reset.ip"}
# the scopes whose limit is the operator's to set, and the Hosting field that holds it
_CONFIGURED_LIMITS = {"run_start.ip": "runs_per_ip_hour", "run_start_daily.ip": "runs_per_ip_day",
                      "public_read.run": "public_reads_per_minute",
                      "booking_verify.calls": "booking_verify_calls_per_min"}


def rate_limit(scope: str, hosting: Hosting | None = None) -> tuple[int, float]:
    """``(limit, per seconds)`` of a scope, original, amended or public. ``KeyError`` for an unknown one:
    a typo in a route must fail its first test, not run unlimited. A scope the deployment configures
    (:data:`_CONFIGURED_LIMITS`) answers the deployment's own limit over the table's window, and is a
    ``TypeError`` without ``hosting``: for the same reason, a route that forgets to pass it must fail
    its first test, not quietly run on the default while the operator's setting is ignored. Every
    other scope answers its table's value either way."""
    for table in (RATE_LIMITS, AMENDED_RATE_LIMITS, PUBLIC_RATE_LIMITS):
        if scope in table:
            limit, per = table[scope]
            break
    else:
        raise KeyError(scope)
    configured = _CONFIGURED_LIMITS.get(scope)
    if configured is None:
        return limit, per
    if hosting is None:
        raise TypeError(f"rate_limit({scope!r}) needs the deployment's Hosting: its limit is the operator's to set")
    return int(getattr(hosting, configured)), per


def login_email_key(email: str, address: str) -> str:
    """What the 10/hour ``login.email`` bucket is keyed by: the account AND the caller's /64 (spec
    §5.1, decision 2). Keyed by the e-mail alone it is a targeted lock-out — anyone who knows a
    client's address keeps their bucket empty with ten requests an hour."""
    return f"{normalise_email(email)}|{ip_bucket(address)}"


_MAX_KEY_CHARS = 320    # a key is an address, a workspace id or an e-mail; anything longer shares a bucket


def ip_bucket(address: str) -> str:
    """What a per-address limit is keyed by: an IPv4 address as it is, an IPv6 address as its **/64**.
    One IPv6 host is routinely handed a whole /64 — 2**64 addresses — so a limit per /128 is no limit
    for anyone who rotates inside their own prefix. Anything that is not an address (``"unknown"``) is
    kept as it is and shares one bucket."""
    try:
        ip = ipaddress.ip_address(address.strip().partition("%")[0])     # "fe80::1%eth0": the zone is not the peer
    except ValueError:
        return address
    if ip.version == 6 and ip.ipv4_mapped is not None:                  # ::ffff:198.51.100.7 is that IPv4 peer
        ip = ip.ipv4_mapped
    if ip.version == 4:
        return str(ip)
    return f"{ipaddress.IPv6Address(int(ip) >> 64 << 64)}/64"


def _bucket_key(scope: str, key: str) -> str:
    # The scope's suffix names the kind of key (RATE_LIMITS). Normalised HERE so that no call site can
    # forget: "Karin@…" and "karin@…" are one account, one /64 is one client, and a ".run" or ".page" key — a
    # public scout's share token or a booking page's token, each a credential — is kept as its SHA-256 only.
    if scope.endswith(".ip"):
        key = ip_bucket(key)
    elif scope.endswith(".email"):
        key = normalise_email(key)
    elif scope.endswith((".run", ".page")):
        key = hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()
    return key[:_MAX_KEY_CHARS]


class RateLimiter:
    """Token buckets in memory — right for a service that is exactly one process (spec §5.4), and
    gone on restart, which errs towards letting people in.

    A bucket holds ``limit`` tokens and refills at ``limit / per_seconds``, so a burst of ``limit``
    is allowed and the long-run rate is the stated one.

    Memory is bounded **per scope**, and never by forgetting a bucket that still says something. A
    bucket that has refilled completely is the same as no bucket, so those are dropped — by a periodic
    sweep, and on demand when a scope is full. A scope that is full of buckets which have *not*
    refilled **refuses new keys** until one has. The alternative, evicting the least recently used
    bucket, hands out fresh allowances: ten wrong passwords for an address, a flood of other keys to
    push that bucket out, ten more. One table per scope for the same reason — every request creates a
    ``default.ip`` bucket, and that churn must never be able to touch ``login.email``.

    The public scopes (:data:`PUBLIC_RATE_LIMITS`), sign-up and password reset are the exception, and
    **evict their oldest bucket** instead (:data:`_EVICT_WHEN_FULL`; ledger Ruling 17 REVISED): refusing
    there, anyone who rotates addresses could lock every new visitor out, and what an evicted address gets
    back is bounded anyway by what stands behind those scopes — the day's € ceiling, the run slots and a
    share, invitation or reset token nobody can guess. The sign-in scopes keep refusing: there a fresh
    allowance is a fresh set of password guesses."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, *, max_buckets: int = 50_000,
                 sweep_every: int = 1_000) -> None:
        self._clock = clock
        self._max_buckets = max(1, max_buckets)             # per scope
        self._sweep_every = max(1, sweep_every)
        self._calls = 0
        self._scopes: dict[str, dict[str, list[float]]] = {}    # scope → key → [tokens, updated_at, refilled_at]
        self._full_until: dict[str, float] = {}             # a full scope is not rescanned before this (see _sweep)
        self._warned_at: dict[str, float] = {}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return sum(len(table) for table in self._scopes.values())

    def allow(self, scope: str, key: str, *, limit: int, per_seconds: float) -> tuple[bool, float]:
        """``(True, 0.0)`` and one token spent, or ``(False, seconds until it is worth trying again)``."""
        allowed, retry, _bucket = self._spend(scope, _bucket_key(scope, key), limit, per_seconds)
        return allowed, retry

    def charge(self, scope: str, key: str, *, limit: int, per_seconds: float) -> Charge | None:
        """:meth:`allow` with a receipt: a :class:`Charge` for the token it spent, or ``None`` when it was denied —
        so there is nothing to hand back. For a token that is handed back when the request it paid for is
        refused for another reason (a public start that admission refuses: ledger Ruling 17 REVISED), where
        :meth:`refund` cannot tell whether the matching ``allow`` succeeded, and a refund after a denied one, or
        a second refund, would mint a free token."""
        normalised = _bucket_key(scope, key)
        allowed, _retry, bucket = self._spend(scope, normalised, limit, per_seconds)
        if not allowed or bucket is None:
            return None
        return Charge(self, scope, normalised, max(1, limit), max(1e-9, per_seconds), bucket)

    def _spend(self, scope: str, key: str, limit: int, per_seconds: float) -> tuple[bool, float, list[float] | None]:
        """The one token-bucket step behind :meth:`allow` and :meth:`charge`, for an already normalised key: also
        the bucket it spent from (``None`` when a full scope refused a new key). A bucket keeps its identity
        while it lives — updated in place — so a :class:`Charge` can tell it from one started after it was
        swept or evicted."""
        limit, per_seconds = max(1, limit), max(1e-9, per_seconds)
        rate = limit / per_seconds
        with self._lock:
            now = self._clock()
            self._calls += 1
            if self._calls % self._sweep_every == 0:
                for name in list(self._scopes):
                    self._sweep(name, now)
            table = self._scopes.setdefault(scope, {})
            bucket = table.get(key)
            if bucket is None and len(table) >= self._max_buckets:
                if now >= self._full_until.get(scope, now):
                    self._sweep(scope, now)
                if len(table) >= self._max_buckets:         # every bucket is still counting
                    if scope not in _EVICT_WHEN_FULL:       # fail closed
                        return False, max(1.0, self._full_until[scope] - now), None
                    del table[next(iter(table))]            # the oldest goes (dicts keep order)
            tokens = float(limit) if bucket is None else min(float(limit), bucket[0] + (now - bucket[1]) * rate)
            allowed = tokens >= 1.0
            if allowed:
                tokens -= 1.0
            if bucket is None:
                bucket = table[key] = [tokens, now, now + (limit - tokens) / rate]
            else:
                bucket[:] = [tokens, now, now + (limit - tokens) / rate]
            return (True, 0.0, bucket) if allowed else (False, (1.0 - tokens) / rate, bucket)

    def refund(self, scope: str, key: str, *, limit: int, per_seconds: float) -> None:
        """Hand back the token :meth:`allow` just spent — for a limit that counts FAILED attempts only
        (spec §5.1, decision 2). Spend first, refund on success: checking first and charging afterwards
        would let every concurrent wrong guess through on the one remaining token. A bucket that is
        gone (swept because it had refilled) needs no refund. It cannot tell whether that ``allow`` was
        granted: where a refusal elsewhere hands the token back, use :meth:`charge` instead."""
        key = _bucket_key(scope, key)
        with self._lock:
            bucket = self._scopes.get(scope, {}).get(key)
            if bucket is not None:
                self._give_back(bucket, max(1, limit), max(1e-9, per_seconds))

    def _refund_charge(self, charge: Charge) -> bool:
        with self._lock:
            if charge.refunded:
                return False
            charge.refunded = True
            if self._scopes.get(charge.scope, {}).get(charge.key) is not charge.bucket:
                return False            # swept or evicted since: whatever stands there now is a new allowance
            self._give_back(charge.bucket, charge.limit, charge.per_seconds)
            return True

    def _give_back(self, bucket: list[float], limit: int, per_seconds: float) -> None:
        """One token back into ``bucket``, never past its ``limit``. The caller holds the lock."""
        rate, now = limit / per_seconds, self._clock()
        tokens = min(float(limit), bucket[0] + (now - bucket[1]) * rate + 1.0)
        bucket[:] = [tokens, now, now + (limit - tokens) / rate]

    def _sweep(self, scope: str, now: float) -> None:
        """Drops the scope's refilled buckets and notes when the next one will have refilled. Spending
        only ever moves a bucket's refill later, so until then a rescan could not free anything — which
        keeps a flood against a full scope at O(1) a request instead of a scan each."""
        table = self._scopes[scope]
        for key in [key for key, (_tokens, _updated, refilled_at) in table.items() if refilled_at <= now]:
            del table[key]
        self._full_until[scope] = min((refilled_at for _tokens, _updated, refilled_at in table.values()), default=now)
        if len(table) >= self._max_buckets and now - self._warned_at.get(scope, -math.inf) >= 60.0:
            self._warned_at[scope] = now        # the scope only: a key is an address or an e-mail
            then = "forgetting the oldest for each new key" if scope in _EVICT_WHEN_FULL else "refusing new keys"
            log.warning("rate limiter: scope %s is full (%d buckets, none refilled yet); %s", scope, len(table), then)


@dataclass(eq=False)
class Charge:
    """The receipt :meth:`RateLimiter.charge` hands back for one token it spent. :meth:`refund` returns that token
    once — a second call is a no-op — and only to the bucket it came from: once that bucket has been swept (it
    had refilled, so the token is already back) or evicted (a full public scope forgot it), a new bucket for the
    same key is a new allowance, and nothing is added to it. The key is an address's bucket or a hash, so it is
    left out of ``repr``."""

    limiter: RateLimiter = field(repr=False)
    scope: str
    key: str = field(repr=False)
    limit: int
    per_seconds: float
    bucket: list[float] = field(repr=False)
    refunded: bool = False

    def refund(self) -> bool:
        """``True`` when this call handed the token back."""
        return self.limiter._refund_charge(self)


def rate_limited(retry_after: float) -> HTTPException:
    seconds = max(1, math.ceil(retry_after))
    return HTTPException(429, f"Too many requests. Try again in {seconds} seconds.",
                         headers={"Retry-After": str(seconds)})


# ── the session cookie ───────────────────────────────────────────────────────

_COOKIE_HOSTED, _COOKIE_PLAIN = "__Host-phiuto_session", "phiuto_session"


def cookie_name(hosting: Hosting) -> str:
    """``__Host-`` makes the browser refuse the cookie unless it is Secure, host-only and ``Path=/`` —
    a sibling sub-domain cannot plant one. It needs https, so local mode and the loopback-http test
    configuration (``hosting.load_hosting`` allows that one exception) use the plain name."""
    return _COOKIE_HOSTED if hosting.hosted and hosting.secure_cookies else _COOKIE_PLAIN


def set_session_cookie(response: Response, hosting: Hosting, token: str, *, max_age_s: int | None = None) -> None:
    # no Domain attribute, ever: that is what makes the cookie host-only. The lifetime is clamped exactly as
    # ControlPlane.create_session clamps the row's, so the cookie never claims to outlive its session.
    # ``max_age_s`` is what the session row itself has left — near the end of its absolute lifetime
    # that is less than session_days, and the browser's copy should not say otherwise.
    days = min(max(1, hosting.session_days), MAX_SESSION_DAYS)
    max_age = days * 86_400 if max_age_s is None else min(days * 86_400, max(1, int(max_age_s)))
    response.set_cookie(cookie_name(hosting), token, max_age=max_age, path="/",
                        secure=hosting.secure_cookies, httponly=True, samesite="lax")


def clear_session_cookie(response: Response, hosting: Hosting) -> None:
    response.delete_cookie(cookie_name(hosting), path="/", secure=hosting.secure_cookies, httponly=True,
                           samesite="lax")


def session_token(request: Request, hosting: Hosting) -> str:
    """The raw session token on this request, or ``""`` — what logout and password change pass back
    to the control plane."""
    return request.cookies.get(cookie_name(hosting), "")


# ── request guards ───────────────────────────────────────────────────────────

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "X-Phiuto-Request"
# Byte-identical to the policy the local demo has always sent. script-src is left to default-src
# 'self' on purpose: the UI never inlines script, so the policy can forbid it outright.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def _hostname(host_header: str) -> str:
    """The name in a ``Host`` header: lower-cased, port and IPv6 brackets removed. ``""`` when the
    header is malformed."""
    value = host_header.strip().lower()
    if value.startswith("["):
        name, bracket, port = value[1:].partition("]")
        if not bracket or (port and not (port.startswith(":") and port[1:].isdigit())):
            return ""
        return name
    if value.count(":") == 1:
        value, _, port = value.partition(":")
        if not port.isdigit():
            return ""
    return value.removesuffix(".")


def peer_is_local(peer: str | None) -> bool:
    """Local mode answers this machine only (``docs/adr/0009``), and the ``Host`` check cannot say
    that: a Host header is whatever a non-browser client writes. So a peer that IS an IP address must
    be a loopback one (``::ffff:127.0.0.1`` included). A peer that is not an address at all — none
    (a unix socket), or a test transport's name — is let through: nothing on another machine arrives
    that way. (A misconfigured trusted proxy could claim anything, a loopback address as well.)"""
    if not peer:
        return True
    try:
        ip = ipaddress.ip_address(peer.strip().partition("%")[0])
    except ValueError:
        return True
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_loopback


def host_allowed(host_header: str | None, hosting: Hosting) -> bool:
    """The DNS-rebinding guard. Local mode answers loopback names only; an internet-facing server
    (hosted or public) answers ``Hosting.allowed_hosts`` only. (``/healthz`` is exempted by the caller,
    not here.)"""
    name = _hostname(host_header or "")
    if not name:
        return False
    if not hosting.internet_facing:
        return name in _LOOPBACK_HOSTS
    return name in {allowed.strip("[]") for allowed in hosting.allowed_hosts}


_DEFAULT_PORTS = {"http": 80, "https": 443}


def _origin_parts(url: str, *, header: bool = False) -> tuple[str, str, int] | None:
    """``(scheme, host, port)`` of an http(s) URL, the scheme's default port filled in — or ``None``
    for anything else, malformed input included (``urlparse`` raises on ``http://[::1`` and on a port
    out of range, and a guard must answer 403 to those, not 500). ``header=True`` is an ``Origin``
    header: it additionally may carry no userinfo, path, query or fragment."""
    try:
        parsed = urlparse(url.strip())
        scheme, host, port = parsed.scheme.lower(), (parsed.hostname or "").lower(), parsed.port
    except ValueError:
        return None
    if scheme not in _DEFAULT_PORTS or not host:
        return None
    if header and (parsed.username is not None or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
        return None
    return scheme, host, _DEFAULT_PORTS[scheme] if port is None else port


def _origin_allowed(origin: str, hosting: Hosting) -> bool:
    theirs = _origin_parts(origin, header=True)
    if theirs is None:
        return False
    if not hosting.internet_facing:
        return theirs[1] in _LOOPBACK_HOSTS
    # Compared as parsed origins, not as strings, and against ``public_url`` rather than
    # ``Hosting.origin`` (which keeps the netloc as typed): a browser never sends a default port or
    # userinfo, so PHIUTO_PUBLIC_URL=https://host:443 would boot cleanly and then refuse every POST.
    return theirs == _origin_parts(hosting.public_url) or _from_client(origin, hosting)


# What Sec-Fetch-Site may say: a request of our own origin, or one the browser started itself (a typed URL, a
# bookmark) — plus, for the public scout's site, the other-origin values a fetch from that site carries.
_OWN_SITES = frozenset({"same-origin", "none"})
_CLIENT_SITES = _OWN_SITES | {"cross-site", "same-site"}


def _from_client(origin: str, hosting: Hosting) -> bool:
    """Whether ``origin`` is the public scout's site — ``Hosting.client_origin``, the one origin granted CORS, in
    public mode only (``""`` everywhere else, so every branch that asks this is off in local and hosted mode).
    Compared as a parsed origin, like ``public_url``."""
    if not hosting.public or not hosting.client_origin:
        return False
    theirs = _origin_parts(origin, header=True)
    return theirs is not None and theirs == _origin_parts(hosting.client_origin)


def csrf_problem(method: str, headers: Mapping[str, str], hosting: Hosting) -> str | None:
    """Why a state-changing request is refused, or ``None``. Three independent checks (spec §5.2):

    1. ``X-Phiuto-Request: 1`` — a custom header forces a CORS preflight, and this service grants CORS
       to exactly one origin — the public scout's site (``Hosting.client_origin``), without credentials,
       in public mode only — so no other site's page can send it;
    2. an ``Origin`` header, when present, must be ours (a loopback origin in local mode), or that site;
    3. ``Sec-Fetch-Site``, when present, must be ``same-origin`` or ``none`` — or, for a request whose
       ``Origin`` is that site, ``cross-site`` or ``same-site``: a different origin is what it is.
    """
    if method.upper() in SAFE_METHODS:
        return None
    lowered = {name.lower(): value for name, value in headers.items()}
    if lowered.get(CSRF_HEADER.lower(), "").strip() != "1":
        return f"This request is missing the {CSRF_HEADER} header. Reload the page and try again."
    origin = lowered.get("origin")
    if origin is not None and not _origin_allowed(origin, hosting):
        return "Cross-origin requests are refused."
    sites = _CLIENT_SITES if origin is not None and _from_client(origin, hosting) else _OWN_SITES
    site = lowered.get("sec-fetch-site")
    if site is not None and site.strip().lower() not in sites:
        return "Cross-site requests are refused."
    return None


def security_headers(hosting: Hosting, path: str) -> dict[str, str]:
    headers = {
        "Content-Security-Policy": CONTENT_SECURITY_POLICY,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
        "Cross-Origin-Opener-Policy": "same-origin",
    }
    if path.startswith("/api/"):
        headers["Cache-Control"] = "no-store"     # API responses carry personal data
    elif path.startswith("/ui/"):
        # revalidate every time (the static files carry an ETag, so an unchanged file costs a 304):
        # without it a browser keeps running last release's scripts against this release's API
        headers["Cache-Control"] = "no-cache"
    if hosting.internet_facing:
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return headers


def client_ip(request: Request, trusted_header: str = "") -> str:
    """The peer address as the ASGI server reports it. ``X-Forwarded-For`` is deliberately NOT read
    here: anyone can send that header. Behind the reverse proxy, uvicorn's ``--proxy-headers``
    rewrites the peer from it — and only for proxies listed in ``--forwarded-allow-ips`` — so the
    trust decision is made once, in deployment config, and not per call site. This is the full
    address; :class:`RateLimiter` keys its ``*.ip`` scopes by :func:`ip_bucket` of it.

    ``trusted_header`` is the operator's opt-in (``PHIUTO_CLIENT_IP_HEADER``, spec §5.2) for a
    platform that delivers the client address in a header of its own — Fly's ``Fly-Client-IP``. Unset,
    no header is read. Set, the header is believed only when it holds exactly one IP address; anything
    else (a list, a name, nothing) falls back to the peer rather than becoming a bucket key."""
    peer = request.client.host if request.client else "unknown"
    if not trusted_header:
        return peer
    claimed = request.headers.get(trusted_header, "").strip()
    try:
        return str(ipaddress.ip_address(claimed)) if claimed else peer
    except ValueError:
        return peer


# ── resolving the principal ──────────────────────────────────────────────────


class NoAccounts(HTTPException):
    """404 ``public_mode``: a public server has no accounts, so no route that needs a principal — or
    manages an account — answers there (ledger Ruling 2). An ``HTTPException`` with a ``code``, which
    the server's error handler reads as it reads ``server.Problem``'s."""

    code = "public_mode"

    def __init__(self) -> None:
        super().__init__(404, "This public service has no accounts.")


def resolve_principal(request: Request, control: ControlPlane, hosting: Hosting) -> Principal | None:
    """The caller, or ``None`` when hosted and not signed in — and ALWAYS ``None`` in public mode, where
    no cookie is read. Public mode is checked first: read as "not hosted" it would be handed the local
    demo's synthetic principal, whose workspace is the data dir itself. For routes that answer either way."""
    if hosting.public:
        return None
    if not hosting.hosted:
        return LOCAL_PRINCIPAL
    found = control.get_session(session_token(request, hosting))
    if found is None:
        return None
    _session, user, workspace = found
    return Principal(user_id=user.id, email=user.email, workspace_id=workspace.id, workspace_name=workspace.name)


def principal_dependency(control: ControlPlane, hosting: Hosting) -> Callable[[Request], Principal]:
    """A FastAPI dependency: ``principal: Principal = Depends(principal_dependency(control, hosting))``.
    Local mode yields :data:`LOCAL_PRINCIPAL`; hosted mode reads the session cookie or answers 401;
    public mode answers :class:`NoAccounts` (404) for every such route. A plain ``def`` so FastAPI runs
    the SQLite read in its thread pool, off the event loop."""

    def require_principal(request: Request) -> Principal:
        if hosting.public:
            raise NoAccounts()
        principal = resolve_principal(request, control, hosting)
        if principal is None:
            raise HTTPException(401, "Sign in to continue.")
        return principal

    return require_principal
