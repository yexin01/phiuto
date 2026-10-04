"""Passwords, the session cookie and the request guards (docs/adr/0011, spec §5.1–5.2).

Every rule in ``auth.py`` is a plain function of its inputs, so most of this file needs no app. The
last tests wire the dependency into a throwaway FastAPI app to prove the cookie really round-trips.
"""

import asyncio
import base64
import threading
from pathlib import Path

import pytest
from fastapi import Depends, FastAPI, Request
from starlette.datastructures import Headers
from starlette.responses import JSONResponse, Response
from starlette.testclient import TestClient

from phiuto import auth
from phiuto.auth import (LOCAL_PRINCIPAL, RATE_LIMITS, Principal, RateLimiter, authenticate, client_ip, cookie_name,
                         csrf_problem, hash_password, host_allowed, principal_dependency, rate_limited,
                         security_headers, validate_email, validate_password, verify_password)
from phiuto.control import ControlPlane
from phiuto.hosting import Hosting

SECRET = "dummy-auth-secret-" + "x" * 24         # ≥ 32 characters; worded so the commit guard sees a placeholder
LOCAL = Hosting()
HOSTED = Hosting(mode="hosted", public_url="https://app.phiuto.example", secret=SECRET,
                 allowed_hosts=("app.phiuto.example", "phiuto-staging.example"))
HOSTED_LOOPBACK = Hosting(mode="hosted", public_url="http://127.0.0.1:8000", secret=SECRET, allowed_hosts=("127.0.0.1",))
PASSWORD = "correct horse battery staple"


# ── passwords ────────────────────────────────────────────────────────────────

def test_a_password_round_trips_in_the_format_the_spec_names():
    stored = hash_password(PASSWORD)
    scheme, log_n, r, p, salt, digest = stored.split("$")
    assert (scheme, log_n, r, p) == ("scrypt", "15", "8", "1")
    assert len(base64.b64decode(salt)) == 16 and len(base64.b64decode(digest)) == 32
    assert verify_password(PASSWORD, stored) and not verify_password(PASSWORD + " ", stored)
    assert not verify_password("", stored)
    assert hash_password(PASSWORD) != stored, "a fresh salt every time"
    assert verify_password("lösenord med åäö och 🔑", hash_password("lösenord med åäö och 🔑"))
    with pytest.raises(ValueError):                  # never hash what verify_password would then refuse
        hash_password("x" * 257)
    assert not verify_password("x" * 257, stored)


@pytest.mark.parametrize("stored", [
    "", "scrypt", "scrypt$", "plaintext-password", "bcrypt$15$8$1$AAAA$AAAA", "scrypt$15$8$1$not base64$AAAA",
    "scrypt$x$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAA", "scrypt$15$8$1$AAAAAAAAAAAAAAAAAAAAAA==$",
    "scrypt$15$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AA==",                       # a one-byte digest: 1 guess in 256
    "scrypt$40$8$1$AAAAAAAAAAAAAAAAAAAAAA==$" + "A" * 43 + "=",          # asks for a terabyte: refused by maxmem
    "scrypt$0$8$1$AAAAAAAAAAAAAAAAAAAAAA==$" + "A" * 43 + "=", "scrypt$15$8$1$a$b$c$d"])
def test_a_malformed_stored_hash_is_a_mismatch_never_an_exception(stored):
    assert verify_password(PASSWORD, stored) is False
    assert verify_password("", stored) is False


def test_an_unknown_email_costs_the_same_hash_as_a_wrong_password(tmp_path, monkeypatch):
    control = ControlPlane(tmp_path / "control.sqlite3", SECRET)
    ws = control.create_workspace("Nordlys AB")
    user = control.create_user(ws.id, "karin@nordlys.example", hash_password(PASSWORD))
    verified: list[str] = []
    real = auth.verify_password

    def spy(password: str, stored: str) -> bool:
        verified.append(stored)
        return real(password, stored)
    monkeypatch.setattr(auth, "verify_password", spy)

    assert asyncio.run(authenticate(control, "KARIN@nordlys.example", PASSWORD)).id == user.id
    assert asyncio.run(authenticate(control, "karin@nordlys.example", "wrong password!")) is None
    assert asyncio.run(authenticate(control, "nobody@nordlys.example", PASSWORD)) is None
    # the unknown address still went through one full scrypt — against the dummy, which nothing matches
    assert verified == [user.pw_hash, user.pw_hash, auth.DUMMY_HASH]
    assert auth.DUMMY_HASH.startswith("scrypt$15$8$1$") and not real(PASSWORD, auth.DUMMY_HASH)
    control.close()


def test_text_no_database_could_hold_is_a_wrong_password_not_a_crash(tmp_path, monkeypatch):
    """``json.loads('"\\ud800"')`` is a lone surrogate and pydantic accepts it as a ``str``: on the
    unauthenticated login and sign-up routes that was a UnicodeEncodeError, i.e. a 500 and a traceback."""
    control = ControlPlane(tmp_path / "control.sqlite3", SECRET)
    control.create_user(control.create_workspace("Nordlys AB").id, "karin@nordlys.example", hash_password(PASSWORD))
    paid: list[int] = []
    real = auth._scrypt
    monkeypatch.setattr(auth, "_scrypt", lambda *args: (real(*args), paid.append(1))[0])     # counts COMPLETED hashes
    lone = "\ud800"
    for email, password in ((f"{lone}@nordlys.example", PASSWORD), ("karin@nordlys.example", lone * 12),
                            (f"{lone}@nordlys.example", lone * 12)):
        assert asyncio.run(authenticate(control, email, password)) is None
    assert len(paid) == 3, "hostile input pays for its scrypt like any other: it is not a cheaper probe"
    assert "cannot be used" in validate_password(lone * 12) and validate_email(f"{lone}@nordlys.example") is not None
    with pytest.raises(ValueError, match="cannot be used") as refused:
        hash_password(lone * 12)
    assert not isinstance(refused.value, UnicodeError), "a sentence for the client, not a codec error"
    assert verify_password(lone * 12, hash_password(PASSWORD)) is False
    control.close()


# ── hashing has a pool of its own, and the pool has a bound ──────────────────

def test_password_hashing_never_runs_on_the_shared_default_executor(monkeypatch):
    threads: list[str] = []
    real = auth.verify_password

    def spy(password: str, stored: str) -> bool:
        threads.append(threading.current_thread().name)
        return real(password, stored)
    monkeypatch.setattr(auth, "verify_password", spy)
    stored = asyncio.run(auth.hash_password_async(PASSWORD))
    assert asyncio.run(auth.verify_password_async(PASSWORD, stored)) is True
    assert len(threads) == 1 and threads[0].startswith("scrypt"), threads      # asyncio.to_thread's are "asyncio_N"
    assert (auth._HASH_WORKERS, auth._HASH_BACKLOG) == (2, 16), "2 × 32 MiB at once, and nobody waits behind more than 16"


def test_a_burst_of_sign_ins_is_refused_at_the_bound_instead_of_queueing_without_limit():
    pool = auth._HashPool(workers=1, backlog=2)
    release, ran = threading.Event(), []

    def slow(name: str) -> str:
        ran.append(name)
        release.wait(10)
        return name

    async def scenario() -> None:
        running, queued = asyncio.ensure_future(pool.run(slow, "first")), asyncio.ensure_future(pool.run(slow, "second"))
        await asyncio.sleep(0.05)
        assert pool.pending == 2
        with pytest.raises(auth.SignInBusy) as refused:              # the third: refused at once, not parked
            await pool.run(slow, "third")
        assert refused.value.status_code == 429 and refused.value.headers == {"Retry-After": "2"}
        assert "Try again" in refused.value.detail
        queued.cancel()                                              # a client that hangs up frees its place…
        await asyncio.sleep(0.05)
        assert pool.pending == 1, "…but a hash that is already running still counts: it still holds its memory"
        waiting = asyncio.ensure_future(pool.run(slow, "fourth"))
        await asyncio.sleep(0.05)
        release.set()
        assert await running == "first" and await waiting == "fourth" and pool.pending == 0

    asyncio.run(scenario())
    assert ran == ["first", "fourth"], "the refused and the abandoned sign-in never cost a hash"


def test_a_full_pool_answers_429_through_authenticate_before_any_verdict(tmp_path, monkeypatch):
    control = ControlPlane(tmp_path / "control.sqlite3", SECRET)
    control.create_user(control.create_workspace("Nordlys AB").id, "karin@nordlys.example", hash_password(PASSWORD))
    full = auth._HashPool(workers=1, backlog=1)
    full._pending = 1
    monkeypatch.setattr(auth, "_hash_pool", full)
    for email in ("karin@nordlys.example", "nobody@nordlys.example"):        # the same answer for both: no oracle
        with pytest.raises(auth.SignInBusy):
            asyncio.run(authenticate(control, email, PASSWORD))
    with pytest.raises(auth.SignInBusy):
        asyncio.run(auth.hash_password_async(PASSWORD))
    control.close()


# ── the operator-issued reset link ───────────────────────────────────────────

def test_a_reset_link_sets_a_checked_password_once_and_signs_everyone_out(tmp_path, monkeypatch):
    control = ControlPlane(tmp_path / "control.sqlite3", SECRET)
    user = control.create_user(control.create_workspace("Nordlys AB").id, "karin@nordlys.example", hash_password(PASSWORD))
    session, link, fresh = control.create_session(user.id, 14), control.create_reset(user.id), "a brand new pass phrase"
    hashed: list[str] = []
    real = auth.hash_password
    monkeypatch.setattr(auth, "hash_password", lambda password: hashed.append(password) or real(password))
    for bad, why in (("short", "10 characters"), ("Karin@Nordlys.example", "e-mail address"),
                     ("\ud800" * 12, "cannot be used")):
        with pytest.raises(auth.ResetRefused, match=why):
            asyncio.run(auth.reset_password(control, link, bad))
    with pytest.raises(auth.ResetRefused, match="not valid"):
        asyncio.run(auth.reset_password(control, "made-up-link", fresh))
    assert hashed == [] and control.peek_reset(link) is not None, "a refusal costs no scrypt and does not burn the link"
    changed = asyncio.run(auth.reset_password(control, link, fresh))
    assert changed.id == user.id and verify_password(fresh, changed.pw_hash)
    assert not verify_password(PASSWORD, changed.pw_hash)
    assert control.get_session(session) is None, "whoever held the old password is signed out"
    with pytest.raises(auth.ResetRefused, match="not valid"):                # single use
        asyncio.run(auth.reset_password(control, link, "yet another pass phrase"))
    assert asyncio.run(authenticate(control, "karin@nordlys.example", fresh)).id == user.id
    control.close()


def test_password_rules_are_length_and_not_your_email():
    assert validate_password("nine char") is not None and "10 characters" in validate_password("short")
    assert validate_password("ten chars!") is None and validate_password("x" * 256) is None
    assert "256" in validate_password("x" * 257)
    assert validate_password("Karin@Nordlys.example", "karin@nordlys.example") is not None
    assert validate_password("karin@nordlys.example", "") is None       # nothing to compare with
    assert validate_password("no digits or symbols needed") is None     # length is the only strength rule


@pytest.mark.parametrize("email, fine", [
    ("karin@nordlys.example", True), ("  Karin.Lindqvist+leads@Nordlys.Example ", True), ("o'brien@nordlys.example", True),
    ("", False), ("karin", False), ("karin@", False), ("@nordlys.example", False), ("karin@nordlys", False),
    ("karin@@nordlys.example", False), ("karin lindqvist@nordlys.example", False), ("karin@nordlys..example", False),
    ("karin@-nordlys.example", False), ("karin@nordlys.example\r\nBcc: x@evil.example", False),
    ("<karin@nordlys.example>", False), ("k" * 65 + "@nordlys.example", False), ("k@" + "n" * 250 + ".example", False)])
def test_an_email_is_checked_for_shape_only(email, fine):
    assert (validate_email(email) is None) is fine


# ── rate limiting ────────────────────────────────────────────────────────────

class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_the_bucket_allows_a_burst_then_the_stated_rate():
    clock = FakeClock()
    limiter = RateLimiter(clock)
    login = dict(limit=5, per_seconds=60.0)
    assert [limiter.allow("login.ip", "198.51.100.7", **login)[0] for _ in range(5)] == [True] * 5
    allowed, retry = limiter.allow("login.ip", "198.51.100.7", **login)
    assert not allowed and retry == pytest.approx(12.0)                  # one token per 12 s
    clock.t += 6
    assert limiter.allow("login.ip", "198.51.100.7", **login) == (False, pytest.approx(6.0))
    clock.t += 6
    assert limiter.allow("login.ip", "198.51.100.7", **login) == (True, 0.0)
    assert limiter.allow("login.ip", "198.51.100.7", **login)[0] is False   # a refusal does not cost a token either
    # another address, and another scope for the same address, have their own buckets
    assert limiter.allow("login.ip", "203.0.113.9", **login)[0] and limiter.allow("signup.ip", "198.51.100.7", **login)[0]
    clock.t += 3600
    assert [limiter.allow("login.ip", "198.51.100.7", **login)[0] for _ in range(6)] == [True] * 5 + [False]


def test_the_limiter_cannot_be_grown_without_bound_and_a_full_scope_fails_closed():
    clock = FakeClock()
    limiter = RateLimiter(clock, max_buckets=100, sweep_every=50)
    email = dict(limit=10, per_seconds=3600.0)
    answers = [limiter.allow("login.email", f"user{n}@flood.example", **email) for n in range(1000)]   # made-up addresses
    assert len(limiter) == 100
    assert [ok for ok, _ in answers] == [True] * 100 + [False] * 900, "a full scope refuses NEW keys; it forgets nobody"
    assert answers[100][1] == pytest.approx(360.0), "Retry-After is when the first bucket will have refilled"
    assert limiter.allow("login.email", "user0@flood.example", **email)[0], "a key that has its bucket is served as ever"
    assert limiter.allow("login.ip", "198.51.100.7", limit=5, per_seconds=60.0)[0], "one full scope is not another's problem"
    clock.t += 361                                   # the 99 buckets that spent one token have refilled: they say nothing
    assert limiter.allow("login.email", "late@flood.example", **email)[0]
    assert len(limiter) == 3                         # user0 (two tokens spent), late, and the login.ip bucket
    clock.t += 3601
    for n in range(50):
        limiter.allow("default.ip", "198.51.100.7", limit=300, per_seconds=60.0)
    assert len(limiter) == 1, "idle buckets are swept"


def test_a_flood_of_other_keys_cannot_buy_a_locked_out_address_fresh_guesses(caplog):
    """The finding: with one shared LRU table, ten wrong passwords → one request from each of
    ``max_buckets + 1`` addresses → the e-mail's bucket was evicted → ten more guesses, indefinitely."""
    clock = FakeClock()
    limiter = RateLimiter(clock, max_buckets=200, sweep_every=10_000)
    victim, (limit, per) = "karin@nordlys.example", RATE_LIMITS["login.email"]
    guesses = 0
    for _round in range(3):
        while limiter.allow("login.email", victim, limit=limit, per_seconds=per)[0]:
            guesses += 1
        for n in range(201):                         # every request makes a default.ip bucket: a flood of addresses…
            limiter.allow("default.ip", f"203.0.{n >> 8}.{n & 255}", limit=300, per_seconds=60.0)
            limiter.allow("login.email", f"user{n}@flood.example", limit=limit, per_seconds=per)   # …and of e-mails
        clock.t += 5.0
    assert guesses == limit, "ten an hour means ten, whatever else is going on"
    allowed, retry = limiter.allow("login.email", "KARIN@Nordlys.example ", limit=limit, per_seconds=per)
    assert not allowed and retry > 300, "and spelling the address differently is not a fresh bucket either"
    warnings = [r.getMessage() for r in caplog.records if "is full" in r.getMessage()]
    assert warnings and all("@" not in w and "203.0." not in w for w in warnings), "the operator is told — not whom"


def test_a_flood_against_a_full_scope_costs_one_scan_not_one_per_request():
    clock = FakeClock()
    limiter = RateLimiter(clock, max_buckets=50, sweep_every=10_000)
    scans: list[str] = []
    sweep = limiter._sweep
    limiter._sweep = lambda scope, now: (scans.append(scope), sweep(scope, now))[1]
    for n in range(2_000):
        limiter.allow("signup.ip", f"198.51.{n >> 8}.{n & 255}", limit=5, per_seconds=3600.0)
    assert scans == ["signup.ip"], "until a bucket can have refilled, a rescan could not free anything"
    clock.t += 721                                   # one token back at 5/hour: every bucket has refilled
    assert limiter.allow("signup.ip", "192.0.2.1", limit=5, per_seconds=3600.0)[0] and scans == ["signup.ip"] * 2


@pytest.mark.parametrize("address, bucket", [
    ("198.51.100.7", "198.51.100.7"), ("2001:db8:0:1::5", "2001:db8:0:1::/64"),
    ("2001:db8:0:1:ffff:ffff:ffff:ffff", "2001:db8:0:1::/64"), ("2001:DB8:0:2::5", "2001:db8:0:2::/64"),
    ("::ffff:198.51.100.7", "198.51.100.7"), ("fe80::1%eth0", "fe80::/64"), ("::1", "::/64"),
    ("unknown", "unknown"), ("", "")])
def test_an_ipv6_client_is_its_64_not_one_of_its_18_quintillion_addresses(address, bucket):
    assert auth.ip_bucket(address) == bucket


def test_rotating_inside_a_64_does_not_reset_a_per_address_limit():
    limiter = RateLimiter(FakeClock())
    login = dict(limit=5, per_seconds=60.0)
    answers = [limiter.allow("login.ip", f"2001:db8:0:1::{n:x}", **login)[0] for n in range(8)]
    assert answers == [True] * 5 + [False] * 3 and len(limiter) == 1
    assert limiter.allow("login.ip", "2001:db8:0:2::1", **login)[0], "the neighbouring /64 is somebody else"
    assert [limiter.allow("login.ip", a, **login)[0] for a in ["198.51.100.7"] * 5 + ["::ffff:198.51.100.7"]][-1] is False
    # only the *.ip scopes read their key as an address: a workspace id that happens to parse as one is left alone
    assert limiter.allow("run_start.workspace", "2001:db8:0:1::1", limit=1, per_seconds=60.0)[0]
    assert limiter.allow("run_start.workspace", "2001:db8:0:1::2", limit=1, per_seconds=60.0)[0]
    limiter.allow("login.email", "k" * 100_000 + "@flood.example", limit=10, per_seconds=3600.0)
    assert max(len(key) for table in limiter._scopes.values() for key in table) <= 320, "a key cannot be a megabyte"


def test_the_limits_are_the_ones_the_spec_states():
    assert RATE_LIMITS == {"login.ip": (5, 60.0), "login.email": (10, 3600.0), "signup.ip": (5, 3600.0),
                           "key_check.workspace": (10, 60.0), "upload.workspace": (30, 60.0),
                           "run_start.workspace": (6, 60.0), "default.ip": (300, 60.0)}
    refusal = rate_limited(11.2)
    assert refusal.status_code == 429 and refusal.headers == {"Retry-After": "12"} and "12 seconds" in refusal.detail
    assert rate_limited(0.0).headers == {"Retry-After": "1"}


# ── the cookie ───────────────────────────────────────────────────────────────

def _set_cookie(hosting: Hosting, *, clear: bool = False) -> str:
    response = Response()
    if clear:
        auth.clear_session_cookie(response, hosting)
    else:
        auth.set_session_cookie(response, hosting, "tok123")
    return response.headers["set-cookie"]


def test_the_hosted_cookie_is_host_prefixed_secure_and_invisible_to_script():
    header = _set_cookie(HOSTED)
    assert cookie_name(HOSTED) == "__Host-phiuto_session" and header.startswith("__Host-phiuto_session=tok123;")
    parts = {p.strip().lower() for p in header.split(";")}
    assert {"secure", "httponly", "samesite=lax", "path=/", f"max-age={14 * 86400}"} <= parts
    assert not any(p.startswith("domain") for p in parts), "__Host- forbids a Domain attribute"
    cleared = _set_cookie(HOSTED, clear=True)
    assert cleared.startswith('__Host-phiuto_session="";') and "Max-Age=0" in cleared and "Secure" in cleared
    # PHIUTO_SESSION_DAYS=99999999999 is accepted at boot: the cookie is clamped exactly as the session row is
    forever = Hosting(mode="hosted", public_url=HOSTED.public_url, secret=SECRET, session_days=99_999_999_999)
    assert f"Max-Age={3650 * 86400};" in _set_cookie(forever)


def test_without_https_the_plain_cookie_name_is_used():
    for hosting in (LOCAL, HOSTED_LOOPBACK):         # a browser would refuse __Host- (and Secure) over http
        header = _set_cookie(hosting)
        assert cookie_name(hosting) == "phiuto_session" and header.startswith("phiuto_session=tok123;")
        assert "secure" not in header.lower() and "HttpOnly" in header and "SameSite=lax" in header


# ── host, CSRF, headers ──────────────────────────────────────────────────────

@pytest.mark.parametrize("host, local, hosted", [
    ("127.0.0.1:8000", True, False), ("127.0.0.1", True, False), ("localhost:8000", True, False),
    ("LOCALHOST", True, False), ("localhost.", True, False), ("[::1]:8000", True, False), ("[::1]", True, False),
    ("::1", True, False), ("app.phiuto.example", False, True), ("APP.phiuto.example:443", False, True),
    ("phiuto-staging.example", False, True), ("evil.example", False, False), ("127.0.0.1.evil.example", False, False),
    ("app.phiuto.example.evil.example", False, False), ("evil.example:app.phiuto.example", False, False),
    ("localhost:notaport", False, False), ("[::1]evil", False, False), ("[::1", False, False),
    ("", False, False), (None, False, False)])
def test_only_our_own_names_are_answered(host, local, hosted):
    assert host_allowed(host, LOCAL) is local
    assert host_allowed(host, HOSTED) is hosted


OURS = {"X-Phiuto-Request": "1"}


@pytest.mark.parametrize("method, headers, refused", [
    ("GET", {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}, False),      # reads are exempt
    ("HEAD", {}, False), ("OPTIONS", {}, False),
    ("POST", {}, True),                                                                      # no custom header
    ("POST", {"X-Phiuto-Request": "true"}, True), ("DELETE", {"Origin": "https://app.phiuto.example"}, True),
    ("POST", OURS, False),                                                                   # curl, tests: no Origin
    ("POST", {**OURS, "Origin": "https://app.phiuto.example"}, False),
    ("PUT", {**OURS, "Origin": "HTTPS://APP.PHIUTO.EXAMPLE"}, False),
    ("POST", {**OURS, "Origin": "https://evil.example"}, True),
    ("POST", {**OURS, "Origin": "http://app.phiuto.example"}, True),                         # scheme is part of it
    ("POST", {**OURS, "Origin": "https://app.phiuto.example.evil.example"}, True),
    ("POST", {**OURS, "Origin": "https://phiuto-staging.example"}, True),                    # allowed HOST ≠ our ORIGIN
    ("POST", {**OURS, "Origin": "null"}, True), ("POST", {**OURS, "Origin": ""}, True),
    ("PATCH", {**OURS, "Sec-Fetch-Site": "cross-site"}, True), ("POST", {**OURS, "Sec-Fetch-Site": "same-site"}, True),
    ("POST", {**OURS, "Sec-Fetch-Site": "same-origin", "Origin": "https://app.phiuto.example"}, False),
    ("POST", {**OURS, "Sec-Fetch-Site": "none"}, False),
    ("post", {"x-phiuto-request": "1", "origin": "https://evil.example"}, True)])             # any header-name case
def test_the_csrf_rule_hosted(method, headers, refused):
    assert (csrf_problem(method, headers, HOSTED) is not None) is refused
    assert (csrf_problem(method, Headers(headers), HOSTED) is not None) is refused           # what starlette hands over


def test_the_csrf_rule_local_accepts_loopback_origins_only():
    for origin in ("http://127.0.0.1:8000", "http://localhost:3000", "http://[::1]:8000", "https://localhost"):
        assert csrf_problem("POST", {**OURS, "Origin": origin}, LOCAL) is None
    for origin in ("https://evil.example", "http://127.0.0.1.evil.example", "null", "file://localhost"):
        assert csrf_problem("POST", {**OURS, "Origin": origin}, LOCAL) == "Cross-origin requests are refused."
    assert "X-Phiuto-Request" in csrf_problem("POST", {"Origin": "http://127.0.0.1:8000"}, LOCAL)


# urlparse() RAISES on the first three; from a middleware that was a 500 and a traceback, not the guard's 403
MALFORMED = ("http://[::1", "http://[x]", "http://localhost:99999", "http://localhost:port", "http://", "://localhost",
             "http://evil.example@localhost", "http://localhost/evil.example", "http://localhost?evil.example", "\ud800")


@pytest.mark.parametrize("origin", MALFORMED)
def test_a_malformed_origin_is_refused_not_a_crash(origin):
    for hosting in (LOCAL, HOSTED, HOSTED_LOOPBACK):
        assert csrf_problem("POST", {**OURS, "Origin": origin}, hosting) == "Cross-origin requests are refused."


@pytest.mark.parametrize("public_url", ["https://app.phiuto.example:443", "https://deploy@app.phiuto.example",
                                        "https://APP.phiuto.example:443/", "https://app.phiuto.example/product"])
def test_a_public_url_written_with_its_default_port_does_not_refuse_every_post(public_url):
    """A browser never sends a default port or userinfo in ``Origin``. Compared as strings, such a
    PHIUTO_PUBLIC_URL booted cleanly and then refused every login, sign-up and run — while every GET worked."""
    hosting = Hosting(mode="hosted", public_url=public_url, secret=SECRET, allowed_hosts=("app.phiuto.example",))
    for ours in ("https://app.phiuto.example", "https://app.phiuto.example:443", "https://app.phiuto.example/"):
        assert csrf_problem("POST", {**OURS, "Origin": ours}, hosting) is None, ours
    for theirs in ("https://app.phiuto.example:8443", "http://app.phiuto.example", "http://app.phiuto.example:443",
                   "https://evil.example", "https://app.phiuto.example.evil.example", "https://deploy@app.phiuto.example"):
        assert csrf_problem("POST", {**OURS, "Origin": theirs}, hosting) == "Cross-origin requests are refused.", theirs
    assert host_allowed("app.phiuto.example", hosting) and host_allowed("app.phiuto.example:443", hosting)
    other_port = Hosting(mode="hosted", public_url="https://app.phiuto.example:8443", secret=SECRET)
    assert csrf_problem("POST", {**OURS, "Origin": "https://app.phiuto.example:8443"}, other_port) is None
    assert csrf_problem("POST", {**OURS, "Origin": "https://app.phiuto.example"}, other_port) is not None
    assert csrf_problem("POST", {**OURS, "Origin": "https://app.phiuto.example"}, Hosting(mode="hosted")) is not None


# the policy the local demo has always sent; the spec keeps it byte-identical (script-src stays implicit 'self')
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def test_the_response_headers_hosted_and_local():
    hosted, local = security_headers(HOSTED, "/api/runs"), security_headers(LOCAL, "/api/runs")
    assert hosted == {
        "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "geolocation=(), camera=(), microphone=()", "Cross-Origin-Opener-Policy": "same-origin",
        "Cache-Control": "no-store", "Strict-Transport-Security": "max-age=31536000; includeSubDomains"}
    assert local == {k: v for k, v in hosted.items() if k != "Strict-Transport-Security"}     # HSTS is hosted-only
    assert "script-src" not in CSP and CSP.count("unsafe-inline") == 1
    for path in ("/", "/healthz", "/apiary"):
        assert "Cache-Control" not in security_headers(HOSTED, path), path                    # no-store is for /api/*
    # the UI's files revalidate, so a browser never runs last release's scripts against this API
    assert security_headers(HOSTED, "/ui/app.js")["Cache-Control"] == "no-cache"
    assert security_headers(LOCAL, "/ui/app.css")["Cache-Control"] == "no-cache"


def _request(headers: dict[str, str] | None = None, client: tuple[str, int] | None = ("198.51.100.7", 40000)) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "method": "GET", "path": "/", "headers": raw, "client": client, "query_string": b""})


def test_the_client_address_is_the_peer_not_a_header_anyone_can_send():
    spoofed = _request({"X-Forwarded-For": "203.0.113.9", "X-Real-IP": "203.0.113.9", "Forwarded": "for=203.0.113.9"})
    assert client_ip(spoofed) == "198.51.100.7"
    assert client_ip(_request(client=None)) == "unknown"


def test_local_mode_knows_this_machine_by_its_peer_address():
    """What the local-mode guard asks (api.middleware.Guards): an IP peer must be loopback; no peer at all (a
    unix socket) or a transport's name (the test client) cannot come from another machine."""
    for peer in ("127.0.0.1", "127.1.2.3", "::1", "::ffff:127.0.0.1", " 127.0.0.1 ", None, "", "testclient"):
        assert auth.peer_is_local(peer), peer
    for peer in ("203.0.113.9", "192.168.1.20", "10.0.0.7", "::ffff:10.0.0.7", "fe80::1%eth0", "0.0.0.0", "::",
                 "2001:db8::1"):
        assert not auth.peer_is_local(peer), peer


# ── the principal ────────────────────────────────────────────────────────────

def test_local_mode_needs_no_login_and_no_database():
    require = principal_dependency(None, LOCAL)      # type: ignore[arg-type] — must not be touched in local mode
    assert require(_request()) is LOCAL_PRINCIPAL
    assert LOCAL_PRINCIPAL == Principal(user_id="local", email="", workspace_id="local",
                                        workspace_name=LOCAL_PRINCIPAL.workspace_name, local=True)


def _app(control: ControlPlane, hosting: Hosting) -> FastAPI:
    app = FastAPI()
    require = principal_dependency(control, hosting)

    @app.post("/login/{user_id}")
    def login(user_id: str) -> Response:
        response = JSONResponse({"ok": True})
        auth.set_session_cookie(response, hosting, control.create_session(user_id, hosting.session_days))
        return response

    @app.post("/logout")
    def logout(request: Request) -> Response:
        control.delete_session(auth.session_token(request, hosting))
        response = JSONResponse({"ok": True})
        auth.clear_session_cookie(response, hosting)
        return response

    @app.get("/whoami")
    def whoami(principal: Principal = Depends(require)) -> dict:
        return principal.__dict__
    return app


def test_the_workspace_comes_from_the_session_cookie_and_only_from_it(tmp_path: Path):
    control = ControlPlane(tmp_path / "control.sqlite3", SECRET)
    ws = control.create_workspace("Nordlys AB")
    user = control.create_user(ws.id, "karin@nordlys.example", "scrypt$stub")
    with TestClient(_app(control, HOSTED), base_url="https://app.phiuto.example") as browser:
        refused = browser.get("/whoami")
        assert refused.status_code == 401 and refused.json() == {"detail": "Sign in to continue."}
        assert browser.get("/whoami", headers={"Cookie": "__Host-phiuto_session=forged"}).status_code == 401
        assert browser.get("/whoami", params={"workspace_id": ws.id}).status_code == 401      # no route takes one
        browser.post(f"/login/{user.id}")
        assert browser.get("/whoami").json() == {"user_id": user.id, "email": "karin@nordlys.example",
                                                 "workspace_id": ws.id, "workspace_name": "Nordlys AB", "local": False}
        control.set_workspace_status(ws.id, "disabled")
        assert browser.get("/whoami").status_code == 401
        control.set_workspace_status(ws.id, "active")
        browser.post(f"/login/{user.id}")
        assert browser.get("/whoami").status_code == 200
        browser.post("/logout")
        assert "__Host-phiuto_session" not in browser.cookies and browser.get("/whoami").status_code == 401
    control.close()
