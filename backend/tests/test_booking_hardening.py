"""K1g — the booking backend after 5a's security review (docs/security/internal/AUDIT-2026-09-28.md "Booking review";
ledger Ruling 110): a page's address is the OWNER's (M1), a report or an open is charged for what it is (M2), Calendly
is shared fairly between owners (M3), the LOW batch, and a test for each mutation the review found surviving every
booking test (BK-T). Each test's docstring names the finding and the mutant it kills.

Offline, as ``tests/test_booking_routes.py``: a stand-in engine that finishes at once, the supervisor, the control plane
and the workspaces for real, and Calendly's API as a ``MockTransport``. Every address is from the documentation
ranges."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import sqlite3
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest
from starlette.requests import Request

from phiuto import auth, booking, publicview
from phiuto.api import bodies, deps
from phiuto.api import booking as booking_routes
from phiuto.api.errors import Problem
from phiuto.booking import BookingLink
from phiuto.config import Settings
from phiuto.control import ControlPlane
from phiuto.hosting import HostingConfigError, load_hosting
from phiuto.publicplane import LocalPublicPlane, ScoutBusy, ScoutGone, ScoutRef
from phiuto.store import Store
from tests.conftest import CSRF
from tests.test_booking import calendly_token
from tests.test_booking_routes import (LINK, PAGE, booking_token_rows, calendly, control_of, invitee_answer, links,
                                       new_scout, no_link, owner, owner_links, page_tokens, put_link, report,
                                       report_ids, reported, serve, verify, workspace_rows)
from tests.test_public_api import NOT_FOUND, scout  # noqa: F401 (fixture)
from tests.test_public_mode import ENV, Clock, public_config

BUSY = {"detail": deps.SCOUT_BUSY, "code": "scout_busy"}


def left(client, scope: str, key: str) -> float:
    """Tokens left in ``scope``'s bucket for ``key`` (the test clock never moves, so nothing refills)."""
    bucket = client.app.state.limiter._scopes.get(scope, {}).get(auth._bucket_key(scope, key))
    limit, _per = auth.rate_limit(scope, client.app.state.hosting)
    return float(limit) if bucket is None else bucket[0]


def scout_ref(client, s: dict[str, str]) -> ScoutRef:
    return ScoutRef(*client.app.state.runs.public_lookup(s["id"]))


def wait_until(condition: Callable[[], Any], timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out waiting"
        time.sleep(0.01)


def fail_once(monkeypatch, owner_type: type, name: str) -> list[int]:
    """``owner_type.name`` raises a locked database the first time it is called, and works after."""
    real, calls = getattr(owner_type, name), []

    def failing(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return real(*args, **kwargs)

    monkeypatch.setattr(owner_type, name, failing)
    return calls


def gated_calendly():
    """Calendly standing in with answers that wait until the test lets them go — what happens WHILE a check runs:
    who is inside a call now, and the most that ever were at once."""
    release, lock = threading.Event(), threading.Lock()
    inside: list[httpx.Request] = []
    peak = [0]

    async def handle(request: httpx.Request) -> httpx.Response:
        with lock:
            inside.append(request)
            peak[0] = max(peak[0], len(inside))
        try:
            waited = time.monotonic()
            while not release.is_set() and time.monotonic() - waited < 8:     # a failing test must not hang
                await asyncio.sleep(0.01)
            return httpx.Response(200, json=invitee_answer(""))
        finally:
            with lock:
                inside.remove(request)

    return httpx.MockTransport(handle), release, inside, peak


def hanging_calendly(answers: dict[str, httpx.Response], refs: dict[str, str]):
    """Calendly that never answers an invitee listed in neither ``answers`` nor ``refs``."""
    seen: list[httpx.Request] = []

    async def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        invitee = request.url.path.rsplit("/", 1)[-1]
        if invitee in answers:
            return answers[invitee]
        if invitee in refs:
            return httpx.Response(200, json=invitee_answer(refs[invitee]))
        await asyncio.sleep(30)
        raise AssertionError("a hung call outlived the verification's deadline")

    return httpx.MockTransport(handle), seen


# ── M1: a page's address is the owner's ──────────────────────────────────────


def test_page_addresses_are_the_owners_and_the_share_link_reads_statuses_and_counts(scout):
    """K1g M1 (audit BK-M1: L1-01, L2-01): the SHARE token — read-only, meant to be forwarded, with its exports —
    derived every page token, and the share read printed every page's address, so whoever the link reached could open
    any page and report forged bookings on it. A page's token is keyed by the DELETE token now, the owner's secret.
    Mutants: the share read keeps ``page_url_path``; the page token keyed by the share token again."""
    client = serve(scout)
    s = new_scout(client)
    body = put_link(client, s).json()
    tokens = page_tokens(body)
    assert len(tokens) == 3 and owner_links(client, s) == body
    shared = links(client, s)
    assert set(shared) == {"provider", "url", "links", "counts"}
    assert [set(item) for item in shared["links"]] == [{"lead_id", "status", "label"}] * 3
    assert shared["counts"] == {"issued": 3, "opened": 0, "reported_unverified": 0, "verified": 0, "verify_failed": 0}
    assert PAGE not in json.dumps(shared) and not [token for token in tokens.values() if token in json.dumps(shared)]
    refs = {row["lead_id"]: row["ref"] for row in workspace_rows(client, s)}
    for lead_id, token in tokens.items():
        assert token == booking.page_token(s["delete_token"], refs[lead_id])
        from_share = booking.page_token(s["id"], refs[lead_id])
        assert client.get(f"/api/public/book/{from_share}").content == NOT_FOUND, "the share link opens no page"
        assert report(client, from_share).content == NOT_FOUND
    assert client.get(f"/api/public/book/{tokens[next(iter(tokens))]}").status_code == 200
    # the owner setting the link again derives the same pages again: nothing sent to a prospect breaks
    assert page_tokens(put_link(client, s, "https://meetings.hubspot.com/anna").json()) == tokens


def test_a_page_address_is_read_with_the_scouts_own_delete_token_only(scout):
    """K1g M1: the owner's read is the delete token's — another scout's delete token, the share token or a page's own
    token beside the share token read nothing, the same 404 as every miss. Mutant: the owner's read granted on the
    header's presence."""
    client = serve(scout)
    s, other = new_scout(client), new_scout(client, visitor="198.51.100.7")
    tokens = page_tokens(put_link(client, s).json())
    for wrong in (other["delete_token"], s["id"], next(iter(tokens.values())), "f" * 32, "not-a-token"):
        answer = client.get(f"/api/public/runs/{s['id']}/booking", headers={"X-Phiuto-Delete": wrong})
        assert (answer.status_code, answer.content) == (404, NOT_FOUND), wrong
    assert "page_url_path" in json.dumps(owner_links(client, s)) and "page_url_path" not in json.dumps(links(client, s))


@pytest.mark.parametrize("status", [400, 403, 404, 410, 422])
def test_an_answer_about_one_invitee_is_that_pages_and_the_other_pages_are_still_checked(scout, status):
    """K1g M1.2 (audit BK-M1: L4-01): one invitee a token may not see — a 403 of THAT invitee, a malformed or a
    foreign id — stopped the whole verification as a refused token, so one forged report blocked every real one. It is
    that page's "not confirmed" now, and the next page is asked. Mutant: 403 raising ``CalendlyRefused`` again."""
    answers: dict[str, httpx.Response] = {}
    transport, seen, refs = calendly(answers)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    (bad, _bad_ref), (good, good_ref), _third = reported(client, s)
    answers[bad] = httpx.Response(status, json={"message": "not this one"})
    refs[good] = good_ref
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (200, {"checked": 3, "verified": 1, "not_confirmed": 2, "left": 0})
    assert [item["status"] for item in links(client, s)["links"]] == ["verify_failed", "verified", "verify_failed"]
    assert len(seen) == 3


def test_a_token_refused_part_way_ends_the_check_refused_and_keeps_what_calendly_already_answered(scout):
    """K1g M1.2: only a 401 is about the token: it ends the verification as ``calendly_token_refused`` — and what
    Calendly answered before it stands. Mutant: the verdicts already answered dropped on a refusal."""
    answers: dict[str, httpx.Response] = {}
    transport, seen, refs = calendly(answers)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    (good, good_ref), (refused, _ref), _third = reported(client, s)
    refs[good], answers[refused] = good_ref, httpx.Response(401)
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (400, {"detail": publicview.PUBLIC_VOCAB["calendly_token_refused"],
                                                         "code": "calendly_token_refused"})
    assert [item["status"] for item in links(client, s)["links"]] == ["verified", "reported_unverified",
                                                                      "reported_unverified"]
    assert len(seen) == 2, "nothing is asked after the token is refused"


@pytest.mark.parametrize("status", [429, 500, 503])
def test_calendly_out_of_breath_part_way_stops_the_check_and_keeps_what_it_answered(scout, status):
    """K1g M1.2: a 429, a 5xx or a timeout decides nothing and ends the loop — the pages answered before it keep their
    verdicts, the rest is ``left``. Mutant: the loop going on past an unavailable Calendly."""
    answers: dict[str, httpx.Response] = {}
    transport, seen, refs = calendly(answers)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    (good, good_ref), (busy, _ref), _third = reported(client, s)
    refs[good], answers[busy] = good_ref, httpx.Response(status)
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (200, {"checked": 1, "verified": 1, "not_confirmed": 0, "left": 2})
    assert [item["status"] for item in links(client, s)["links"]] == ["verified", "reported_unverified",
                                                                      "reported_unverified"]
    assert len(seen) == 2


def test_a_page_keeps_up_to_three_reported_invitees_and_counts_every_report(scout):
    """K1g M1.3 (audit BK-M1: L2-02): the FIRST report pinned a page's invitee for good, so a forged report sent first
    hid the prospect's real booking from every check. Up to three distinct invitees are kept now; a fourth, or one
    already kept, is answered 200 and only counted. Mutants: the first report wins again; the cap of three dropped."""
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    for n in (1, 2, 1, 3, 4):
        answer = report(client, token, report_ids(n), visitor=f"198.51.100.{n + 10}")
        assert (answer.status_code, answer.json()["status"]) == (200, "reported_unverified")
    row = workspace_rows(client, s)[0]
    assert json.loads(row["invitees"]) == [report_ids(n)["invitee_uri"] for n in (1, 2, 3)]
    assert row["report_count"] == 5


def test_a_page_is_confirmed_when_any_of_its_invitees_carries_its_reference_and_then_takes_no_more(scout):
    """K1g M1.3: each kept invitee is asked, in the order reported, until one is an active booking carrying the page's
    ref; a confirmed page keeps no invitee more (a report is counted). Mutants: only the first invitee asked; a
    verified page reopened by a report."""
    transport, seen, refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    for n in (1, 2):
        assert report(client, token, report_ids(n)).status_code == 200
    refs[report_ids(2)["invitee_uri"].rsplit("/", 1)[-1]] = workspace_rows(client, s)[0]["ref"]
    assert verify(client, s).json() == {"checked": 1, "verified": 1, "not_confirmed": 0, "left": 0}
    assert len(seen) == 2 and links(client, s)["links"][0]["status"] == "verified"
    # room for a third invitee, and still none is kept: a confirmed page is decided
    late = report(client, token, report_ids(9))
    assert (late.status_code, late.json()["status"]) == (200, "verified")
    row = workspace_rows(client, s)[0]
    assert len(json.loads(row["invitees"])) == 2 and row["report_count"] == 3


def test_a_new_invitee_on_a_page_calendly_did_not_confirm_makes_it_reported_again(scout):
    """K1g M1.3: "Calendly did not confirm it" is about the invitees asked; a new one reported since is unchecked, so
    the page reads "Reported … not verified." again, and the next check asks it. Mutant: the status left as it was."""
    transport, seen, refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    report(client, token, report_ids(1))
    assert verify(client, s).json()["not_confirmed"] == 1
    assert links(client, s)["links"][0]["status"] == "verify_failed"
    assert report(client, token, report_ids(2)).json() == {"status": "reported_unverified", "label": booking.REPORTED}
    refs[report_ids(2)["invitee_uri"].rsplit("/", 1)[-1]] = workspace_rows(client, s)[0]["ref"]
    assert verify(client, s, visitor="203.0.113.21").json()["verified"] == 1


# ── M2: a report and an open are charged for what they are ─────────────────


def test_junk_reports_do_not_lock_a_page_and_a_real_report_after_them_is_taken(scout):
    """K1g M2 (audit BK-M2: L4-03): ``book_report.page`` (five an hour) was charged before the body was read, so five
    junk reports an hour from anywhere shut a page to its prospect's real report. The body is checked first now; the
    address still pays for each (``book_report.ip``). Mutant: the page charged before the report is validated."""
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    per_page, _ = auth.rate_limit("book_report.page")
    per_ip, _ = auth.rate_limit("book_report.ip")
    for n in range(per_page + 2):
        junk = report(client, token, {"event_uri": "x", "invitee_uri": "y"}, visitor=f"198.51.100.{n + 1}")
        assert (junk.status_code, junk.json()["code"]) == (400, "booking_report_invalid")
    assert report(client, token, provider="hubspot", visitor="198.51.100.50").status_code == 400
    assert left(client, "book_report.page", deps.scout_key(token)) == per_page
    assert left(client, "book_report.ip", "198.51.100.1") == per_ip - 1, "the address pays for its junk"
    real = report(client, token, visitor="198.51.100.60")
    assert (real.status_code, real.json()["status"]) == (200, "reported_unverified")
    assert left(client, "book_report.page", deps.scout_key(token)) == per_page - 1


def test_a_report_to_a_page_that_takes_none_costs_that_page_nothing(scout):
    """K1g M2: a HubSpot page detects no booking, so no report fits it — each one, well-formed or not, is refused
    without spending the page's allowance. Mutant: the page charged before its provider is compared."""
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s, "https://meetings.hubspot.com/anna").json()).values()))
    for n in range(7):
        answer = report(client, token, visitor=f"198.51.100.{n + 1}")
        assert (answer.status_code, answer.json()["code"]) == (400, "booking_report_invalid")
    assert left(client, "book_report.page", deps.scout_key(token)) == auth.rate_limit("book_report.page")[0]


def test_opening_a_page_costs_its_scout_a_projection_only_when_one_is_made(scout):
    """K1g M2 (audit BK-M2: L4-10): a page open read its scout's projection charged to nothing — a miss of the 32
    kept projections made one again — while the share link's reads pay ``public_read.run``. A page's opens pay into
    that same allowance of its scout now, and only when a projection is made. Mutant: no charge on the page's
    projection."""
    client = serve(scout, hosting=public_config(public_reads_per_minute=3))
    s = new_scout(client)
    first, second, _third = page_tokens(put_link(client, s).json()).values()
    reads, ref, kept = deps.scout_key(s["id"]), scout_ref(client, s), client.app.state.projections
    assert left(client, "public_read.run", reads) == 3
    assert client.get(f"/api/public/book/{first}").status_code == 200
    assert left(client, "public_read.run", reads) == 2, "the page made the scout's projection: charged"
    assert client.get(f"/api/public/book/{second}").status_code == 200
    assert client.get(f"/api/public/runs/{s['id']}").status_code == 200
    assert left(client, "public_read.run", reads) == 2, "a kept projection costs nothing, whoever reads it"
    kept.forget(ref)
    assert client.get(f"/api/public/book/{first}").status_code == 200
    kept.forget(ref)
    assert client.get(f"/api/public/runs/{s['id']}").status_code == 200
    assert left(client, "public_read.run", reads) == 0, "the page's opens and the share link's reads: one allowance"
    kept.forget(ref)
    assert client.get(f"/api/public/book/{first}").status_code == 429


_CHARGED = {"open": ("booking_page", ("book_view.ip",)), "report": ("report_booking", ("book_report.ip",
                                                                                       "book_report.page")),
            "put": ("set_booking", ("booking_owner.ip",)), "delete": ("revoke_booking", ("booking_owner.ip",)),
            "verify": ("booking", ("booking_verify.ip", "booking_verify.run"))}


@pytest.mark.parametrize("route", sorted(_CHARGED))
def test_a_store_that_cannot_be_read_right_now_hands_back_what_the_booking_route_charged(scout, monkeypatch, route):
    """K1g M2 (audit BK-M2: L2-04; BK-T ``refunded_if_busy`` on PUT, DELETE and verify): a 503 ``scout_busy`` is charged
    to nothing — the site retries through an outage, and every retry drained the allowance. Mutant: any of the five
    routes without ``deps.refunded_if_busy``."""
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    method, scopes = _CHARGED[route]
    visitor = "203.0.113.30"
    keys = {"book_report.page": deps.scout_key(token), "booking_verify.run": deps.scout_key(s["id"])}
    before = {scope: left(client, scope, keys.get(scope, visitor)) for scope in scopes}

    async def busy(*_args: Any, **_kwargs: Any) -> Any:
        raise ScoutBusy()

    plane = client.app.state.public
    monkeypatch.setattr(plane, method, busy)
    headers = {**owner(s), "X-Test-Client": visitor}
    answer = {"open": lambda: client.get(f"/api/public/book/{token}", headers={"X-Test-Client": visitor}),
              "report": lambda: report(client, token, visitor=visitor),
              "put": lambda: client.put(f"/api/public/runs/{s['id']}/booking", json={"url": LINK}, headers=headers),
              "delete": lambda: client.delete(f"/api/public/runs/{s['id']}/booking", headers=headers),
              "verify": lambda: verify(client, s, visitor=visitor)}[route]()
    assert (answer.status_code, answer.json()) == (503, BUSY)
    assert {scope: left(client, scope, keys.get(scope, visitor)) for scope in scopes} == before
    monkeypatch.undo()
    if route == "verify":
        assert verify(client, s, visitor=visitor).status_code == 200, "a check refused as busy leaves no flag behind"


# ── M3: Calendly shared fairly ───────────────────────────────────────────────


def test_a_second_check_of_a_scout_while_one_runs_is_refused_and_costs_nothing(scout):
    """K1g M3 (audit BK-M3: L4-05): one scout, one verification at a time — a second one while the first talks to
    Calendly is 409 ``booking_verify_busy`` (a sentence of the public vocabulary), its charges handed back. Mutant: the
    per-scout flag removed."""
    transport, release, inside, _peak = gated_calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    reported(client, s, 1)
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(verify, client, s)
        try:
            wait_until(lambda: inside)
            second = verify(client, s, visitor="203.0.113.80")
        finally:
            release.set()
        assert (second.status_code, second.json()) == (409, {"detail": publicview.PUBLIC_VOCAB["booking_verify_busy"],
                                                             "code": "booking_verify_busy"})
        assert left(client, "booking_verify.ip", "203.0.113.80") == auth.rate_limit("booking_verify.ip")[0]
        assert first.result(timeout=15).status_code == 200
    assert verify(client, s, visitor="203.0.113.81").status_code == 200, "the flag goes with the check"


def test_at_most_two_checks_talk_to_calendly_at_once_whatever_the_scouts(scout):
    """K1g M3 (audit BK-M3: L4-05 — fifteen addresses reached Calendly 246 times in 25 s and starved every honest
    owner): at most ``booking.VERIFY_AT_ONCE`` verifications talk to Calendly at once, process-wide; a third waits its
    turn inside its own deadline. Mutant: the process-wide semaphore removed."""
    transport, release, inside, peak = gated_calendly()
    client = serve(scout, booking_transport=transport)
    scouts = [new_scout(client, visitor=f"198.51.100.{n + 20}") for n in range(3)]
    for s in scouts:
        put_link(client, s)
        reported(client, s, 1)
    with ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(verify, client, s, None, f"203.0.113.{n + 90}") for n, s in enumerate(scouts)]
        try:
            wait_until(lambda: len(inside) >= 2)
            time.sleep(0.4)
            during = (len(inside), peak[0])
        finally:
            release.set()
        assert during == (2, 2), "the third check waits for a place"
        assert [future.result(timeout=20).status_code for future in futures] == [200, 200, 200]
    assert peak[0] == booking.VERIFY_AT_ONCE == 2


def test_the_minutes_calls_to_calendly_are_one_budget_for_every_owner(scout):
    """K1g M3: each call to Calendly spends one of the minute's calls (``booking_verify.calls``, the operator's
    PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN, process-wide): a check stops where they run out — the rest is ``left`` — and a
    check that could ask nothing is a 429 that costs its owner nothing. Mutant: the per-call charge removed."""
    transport, seen, _refs = calendly()
    client = serve(scout, n=5, booking_transport=transport, hosting=public_config(booking_verify_calls_per_min=3))
    s, other = new_scout(client), new_scout(client, visitor="198.51.100.30")
    for x in (s, other):
        put_link(client, x)
    reported(client, s, 5)
    reported(client, other, 1)
    assert verify(client, s).json() == {"checked": 3, "verified": 0, "not_confirmed": 3, "left": 2}
    assert len(seen) == 3
    refused = verify(client, other, visitor="203.0.113.95")
    assert refused.status_code == 429 and int(refused.headers["retry-after"]) >= 1
    assert len(seen) == 3, "no call past the minute's budget"
    assert left(client, "booking_verify.ip", "203.0.113.95") == auth.rate_limit("booking_verify.ip")[0]
    assert left(client, "booking_verify.run", deps.scout_key(other["id"])) == auth.rate_limit("booking_verify.run")[0]
    assert auth.rate_limit("booking_verify.calls", client.app.state.hosting) == (3, 60.0)


def test_one_scout_is_checked_a_few_times_an_hour_however_many_addresses_ask(scout):
    """K1g M3: ``booking_verify.ip`` alone let an owner rotate addresses; every check of a scout is charged to the
    scout as well (``booking_verify.run``). Mutant: the per-scout charge removed."""
    client = serve(scout)
    s, other = new_scout(client), new_scout(client, visitor="198.51.100.31")
    put_link(client, s)
    put_link(client, other)
    per_scout, _ = auth.rate_limit("booking_verify.run")
    for n in range(per_scout):
        assert verify(client, s, visitor=f"203.0.113.{n + 1}").status_code == 200
    assert verify(client, s, visitor="203.0.113.200").status_code == 429
    assert verify(client, other, visitor="203.0.113.200").status_code == 200, "another scout has its own"


def test_the_operator_sets_the_minutes_calls_to_calendly_and_the_banner_says_them(tmp_path):
    """K1g M3: PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN — a whole number above 0, 60 by default — in the boot banner of
    effective numbers (and ``admin status``). Mutants: the variable not read; the banner line left out."""
    from phiuto.__main__ import _public_numbers

    assert load_hosting(ENV).booking_verify_calls_per_min == 60
    tuned = load_hosting({**ENV, "PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN": "30"})
    assert tuned.booking_verify_calls_per_min == 30 and auth.rate_limit("booking_verify.calls", tuned) == (30, 60.0)
    with pytest.raises(TypeError, match="Hosting"):
        auth.rate_limit("booking_verify.calls")
    for wrong in ("0", "-1", "1.5", "many"):
        with pytest.raises(HostingConfigError, match="PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN"):
            load_hosting({**ENV, "PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN": wrong})
    settings = Settings(offline=True, data_dir=tmp_path)
    assert ("  Bookings        checked with Calendly: 30 calls a minute, 2 checks at once "
            "(PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN)") in _public_numbers(settings, tuned)
    off = load_hosting({**ENV, "PHIUTO_BOOKING_VERIFY": "off"})
    assert "  Bookings        not checked with Calendly (PHIUTO_BOOKING_VERIFY=off)" in _public_numbers(settings, off)


# ── LOW a: the workspace rows written last and deleted first ─────────────────


@pytest.mark.parametrize("half", ["workspace", "control"])
def test_a_revocation_that_fails_half_way_leaves_no_page_open_that_is_not_shown_and_none_comes_back(
        scout, monkeypatch, half):
    """K1g LOW a (audit L2-03, reproduced): revoking deleted the control rows first; a workspace delete that failed
    after it left the workspace rows — pages the owner was still shown that opened nothing — and the next PUT derived
    their tokens again and revived every revoked page. The workspace rows go FIRST now (a page opens only while its row
    names its token), the control rows after. Mutant: the old order."""
    client = serve(scout)
    s = new_scout(client)
    old = page_tokens(put_link(client, s).json())
    fail_once(monkeypatch, Store if half == "workspace" else ControlPlane,
              "revoke_booking" if half == "workspace" else "delete_booking_tokens")
    failed = client.delete(f"/api/public/runs/{s['id']}/booking", headers=owner(s))
    assert (failed.status_code, failed.json()) == (503, BUSY)
    shown = set(page_tokens(owner_links(client, s)).values())
    opening = {token for token in old.values() if client.get(f"/api/public/book/{token}").status_code == 200}
    assert opening == shown, "a page opens exactly when its owner is shown it"
    assert opening == (set(old.values()) if half == "workspace" else set()), \
        "a failed first half removed nothing; a failed second half left the pages shut"
    assert client.delete(f"/api/public/runs/{s['id']}/booking", headers=owner(s)).status_code == 204
    fresh = page_tokens(put_link(client, s).json())
    assert set(fresh) == set(old) and not set(fresh.values()) & set(old.values())
    for token in old.values():
        assert client.get(f"/api/public/book/{token}").content == NOT_FOUND, "a revoked page never comes back"


@pytest.mark.parametrize("half", ["control", "workspace"])
def test_a_link_set_that_fails_half_way_shows_no_page_that_does_not_open(scout, monkeypatch, half):
    """K1g LOW a (audit L3-03): setting wrote the workspace's pages first; a control plane that failed after it left
    pages the owner was shown — and would send to prospects — that opened nothing. The control plane's tokens go FIRST
    now, the workspace's rows LAST. Mutant: the old order."""
    client = serve(scout)
    s = new_scout(client)
    fail_once(monkeypatch, ControlPlane if half == "control" else Store,
              "add_booking_tokens" if half == "control" else "set_booking")
    failed = put_link(client, s)
    assert (failed.status_code, failed.json()) == (503, BUSY)
    assert owner_links(client, s) == links(client, s) == no_link() and workspace_rows(client, s) == []
    tokens = page_tokens(put_link(client, s).json())
    assert len(tokens) == 3
    for token in tokens.values():
        assert client.get(f"/api/public/book/{token}").status_code == 200


# ── LOW b: a migration that two openers race ─────────────────────────────────


def _race(opens: Callable[[], None], n: int = 24) -> list[str]:
    barrier, errors = threading.Barrier(n), []

    def go() -> None:
        barrier.wait()
        try:
            opens()
        except Exception as exc:  # noqa: BLE001 — every failure of the race is what is counted
            errors.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=go) for _ in range(n)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return errors


def test_many_servers_opening_a_k1_control_file_at_once_drop_its_page_end_once(tmp_path):
    """K1g LOW b (audit L4-08: 5 of 48 concurrent opens failed): the check of K1f's migration and its DROP were two
    steps, so two openers of a K1 file both saw ``expires_at`` and the second's DROP failed — a server that would not
    start. The check is made again under the write lock now. Mutant: the DROP outside ``BEGIN IMMEDIATE``."""
    for trial in range(4):
        path = tmp_path / f"control-{trial}.sqlite3"
        ControlPlane(path, "x" * 40).close()
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE booking_tokens")
            db.execute("CREATE TABLE booking_tokens (token_hash TEXT PRIMARY KEY, ws_id TEXT NOT NULL, run_id TEXT NOT "
                       "NULL, lead_id TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL)")
            db.execute("INSERT INTO booking_tokens VALUES(?,?,?,?,?,?)", ("h" * 64, "1" * 12, "0" * 12, "l1",
                                                                          "2030-01-01T00:00:00+00:00",
                                                                          "2030-01-02T00:00:00+00:00"))
        db.close()
        assert _race(lambda: ControlPlane(path, "x" * 40).close()) == []
        control = ControlPlane(path, "x" * 40)
        names = {row["name"] for row in control._all("PRAGMA table_info(booking_tokens)")}
        assert names == {"token_hash", "ws_id", "run_id", "lead_id", "created_at"}
        assert len(control._all("SELECT * FROM booking_tokens")) == 1, "the page it held is kept"
        control.close()


def test_a_k1_shaped_bookings_table_is_rebuilt_once_and_its_share_derived_pages_are_gone(tmp_path):
    """K1g M1 and LOW g: the workspace's ``bookings`` loses its never-read columns and keeps up to three invitees. A
    table of K1's shape held pages whose tokens were derived from the SHARE token — no page's key any more — so it is
    rebuilt, not converted (nothing shipped with it): its pages go, the seller's link stays and the owner's next PUT
    mints pages again. Concurrent openers rebuild it once. Mutants: the rebuild left out; outside ``BEGIN
    IMMEDIATE``."""
    for trial in range(3):
        path = tmp_path / f"ws-{trial}" / "phiuto.sqlite3"
        Store(path).close()
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE bookings")
            db.execute("CREATE TABLE bookings (run_id TEXT NOT NULL, lead_id TEXT NOT NULL, ref TEXT NOT NULL UNIQUE, "
                       "token_hash TEXT NOT NULL UNIQUE, status TEXT NOT NULL DEFAULT 'issued', created_at TEXT NOT "
                       "NULL, opened_at TEXT NOT NULL DEFAULT '', reported_at TEXT NOT NULL DEFAULT '', report_count "
                       "INTEGER NOT NULL DEFAULT 0, provider_event TEXT NOT NULL DEFAULT '', provider_invitee TEXT NOT "
                       "NULL DEFAULT '', verified_at TEXT NOT NULL DEFAULT '', PRIMARY KEY (run_id, lead_id))")
            db.execute("INSERT INTO bookings(run_id,lead_id,ref,token_hash,created_at) VALUES(?,?,?,?,?)",
                       ("a" * 12, "l1", "AbCdEfGh_-123456", "f" * 64, "2030-01-01T00:00:00+00:00"))
            db.execute("INSERT INTO booking_links VALUES(?,?,?,?)", ("a" * 12, "calendly", LINK,
                                                                     "2030-01-01T00:00:00+00:00"))
        db.close()
        assert _race(lambda: Store(path).close(), n=12) == []
        store = Store(path)
        names = {row["name"] for row in store._all("PRAGMA table_info(bookings)")}
        assert names == {"run_id", "lead_id", "ref", "token_hash", "status", "report_count", "invitees", "created_at",
                         "updated_at"}
        assert store.booking_pages("a" * 12) == [] and store.booking_link("a" * 12)["url"] == LINK
        store.close()


def test_a_stale_first_look_never_drops_a_bookings_table_another_opener_already_rebuilt(tmp_path, monkeypatch):
    """K1g LOW b: two openers of a K1 file both see its shape; the one that takes the write lock second must look again
    and find it rebuilt — and often already holding pages the other opener's server minted. Without the second look it
    drops them (a concurrent race errs only by luck: the DROP of a table that exists always succeeds). Mutant: the
    rebuild outside ``BEGIN IMMEDIATE`` with no second look."""
    path = tmp_path / "phiuto.sqlite3"
    store = Store(path)
    store.set_booking("a" * 12, "calendly", LINK, [("l1", "AbCdEfGh_-123456", "f" * 64)])
    store.close()
    real, looks = Store._k1_bookings, []

    def stale(self: Store) -> bool:
        looks.append(1)
        return True if len(looks) == 1 else real(self)      # the first look saw the file before the other rebuilt it

    monkeypatch.setattr(Store, "_k1_bookings", stale)
    reopened = Store(path)
    assert [page["lead_id"] for page in reopened.booking_pages("a" * 12)] == ["l1"] and len(looks) == 2
    reopened.close()


# ── LOW c: a chunked body is read up to its cap ──────────────────────────────


def test_a_body_sent_in_chunks_is_read_only_up_to_its_cap():
    """K1g LOW c (audit L4-09): ``json_object`` read the whole body — up to Guards' 1 MB — before the booking route's
    own 2 KB cap looked at it. It reads the stream and stops at the first chunk past the cap. Mutant:
    ``request.body()`` again."""
    pulled = 0

    async def receive() -> dict[str, Any]:
        nonlocal pulled
        pulled += 1
        return {"type": "http.request", "body": b" " * 1024, "more_body": pulled < 1000}

    request = Request({"type": "http", "method": "POST", "path": "/", "headers": [], "query_string": b""}, receive)
    with pytest.raises(Problem) as refused:
        asyncio.run(bodies.json_object(request, max_bytes=2048))
    assert (refused.value.status_code, refused.value.code) == (413, "body_too_large")
    assert pulled == 3, "two chunks fit the cap; the third crosses it, and nothing after it is read"

    async def small() -> dict[str, Any]:
        return {"type": "http.request", "body": b'{"url": "x"}', "more_body": False}

    fits = Request({"type": "http", "method": "POST", "path": "/", "headers": [], "query_string": b""}, small)
    assert asyncio.run(bodies.json_object(fits, max_bytes=2048)) == {"url": "x"}


# ── LOW d: one scout's link writes wait on the loop, never another scout's ───


def test_link_writes_wait_per_scout_on_the_loop_and_never_for_another_scouts_write(scout, monkeypatch):
    """K1g LOW d (audit L4-06): one process-wide ``threading.Lock``, taken INSIDE the worker thread, made every scout's
    set or revoke wait for any other's — each holding a pool thread while it waited. A lock per scout, awaited on the
    loop BEFORE the worker thread, now. Mutant: the process-wide lock back."""
    client = serve(scout)
    s1, s2 = new_scout(client), new_scout(client, visitor="198.51.100.40")
    ref1, ref2 = scout_ref(client, s1), scout_ref(client, s2)
    plane, link = client.app.state.public, BookingLink("calendly", LINK)
    real, release, entered = Store.set_booking, threading.Event(), []

    def slow(store: Store, run_id: str, *args: Any) -> Any:
        entered.append(run_id)
        if run_id == ref1.run_id:
            assert release.wait(10), "never released"
        return real(store, run_id, *args)

    monkeypatch.setattr(Store, "set_booking", slow)
    first = client.portal.start_task_soon(plane.set_booking, s1["delete_token"], ref1, link, ["a1"])
    try:
        wait_until(lambda: ref1.run_id in entered)
        other = client.portal.start_task_soon(plane.set_booking, s2["delete_token"], ref2, link, ["b1"])
        assert [page.lead_id for page in other.result(timeout=5).pages] == ["b1"], "another scout never waits"
        again = client.portal.start_task_soon(plane.set_booking, s1["delete_token"], ref1, link, ["a2"])
        time.sleep(0.3)
        assert entered.count(ref1.run_id) == 1 and not again.done(), "the same scout's second write waits its turn"
    finally:
        release.set()
    first.result(timeout=5)
    assert [page.lead_id for page in again.result(timeout=5).pages] == ["a1", "a2"]
    assert entered.count(ref1.run_id) == 2


# ── LOW g: one time of change, no column nobody reads, a coarse end ──────────


def test_a_pages_row_keeps_one_time_of_change_and_no_column_nobody_reads(scout):
    """K1g LOW g (audit L1-04): ``provider_event``, ``opened_at``, ``reported_at`` and ``verified_at`` were written and
    never read; one ``updated_at`` stays, and the reported invitees (up to three). The prospect's page says the day it
    ends, never the second its scout started. Mutants: the columns back; the exact end on the page."""
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    ws_id, _run = client.app.state.runs.public_lookup(s["id"])
    with client.app.state.workspaces.reading(ws_id) as store:
        names = {row["name"] for row in store._all("PRAGMA table_info(bookings)")}
    assert names == {"run_id", "lead_id", "ref", "token_hash", "status", "report_count", "invitees", "created_at",
                     "updated_at"}
    page = client.get(f"/api/public/book/{token}").json()
    assert len(page["expires_on"]) == 10 and "T" not in page["expires_on"] and "expires_at" not in page


# ── LOW h: verdicts are not lost to a busy workspace ─────────────────────────


@pytest.mark.parametrize("busy_times", [1, 5])
def test_verdicts_are_written_once_more_when_the_workspace_is_busy_and_else_the_check_is_handed_back(
        scout, monkeypatch, busy_times):
    """K1g LOW h (audit L4-07): Calendly's answers were lost — and the owner's check spent — when the workspace was
    busy at the moment they were written. Written once more now; still busy, the check's charges are handed back (503
    ``scout_busy``). Mutants: no second write; no refund."""
    transport, _seen, refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    ((invitee, ref),) = reported(client, s, 1)
    refs[invitee] = ref
    real, calls = LocalPublicPlane.booking_verdicts, []

    async def flaky(plane: LocalPublicPlane, *args: Any) -> None:
        calls.append(1)
        if len(calls) <= busy_times:
            raise ScoutBusy()
        await real(plane, *args)

    monkeypatch.setattr(LocalPublicPlane, "booking_verdicts", flaky)
    visitor = "203.0.113.33"
    answer = verify(client, s, visitor=visitor)
    status = links(client, s)["links"][0]["status"]
    if busy_times == 1:
        assert (answer.status_code, answer.json()["verified"], status) == (200, 1, "verified")
    else:
        assert (answer.status_code, answer.json(), status) == (503, BUSY, "reported_unverified")
        assert left(client, "booking_verify.ip", visitor) == auth.rate_limit("booking_verify.ip")[0]
        assert left(client, "booking_verify.run", deps.scout_key(s["id"])) == auth.rate_limit("booking_verify.run")[0]
    assert len(calls) == 2


# ── BK-T: the mutations that survived every booking test ─────────────────────


def test_revoking_one_scouts_link_leaves_every_other_scouts_pages_open(scout):
    """BK-T C02b (high if regressed): ``delete_booking_tokens`` without ``WHERE run_id=?`` — one owner's revoke deleted
    every scout's pages — passed all 313 booking tests."""
    client = serve(scout)
    s, other = new_scout(client), new_scout(client, visitor="198.51.100.41")
    put_link(client, s)
    kept = page_tokens(put_link(client, other).json())
    assert client.delete(f"/api/public/runs/{s['id']}/booking", headers=owner(s)).status_code == 204
    for token in kept.values():
        assert client.get(f"/api/public/book/{token}").status_code == 200
    assert len(booking_token_rows(client)) == len(kept)


def _opaque_token() -> str:
    """A token ``booking.calendly_token_ok`` takes that is NOT a JWT — built at runtime, no literal credential."""
    return "opaque" + "".join(chr(ord("a") + n % 26) for n in range(20)) + "0123456789-_"


@pytest.mark.parametrize("shape", ["jwt", "opaque"])
@pytest.mark.parametrize("failure", [401, 403, 302, 429, 500, "hang"])
def test_the_calendly_token_is_in_no_log_answer_or_file_on_any_failure(scout, caplog, monkeypatch, failure, shape):
    """BK-T E14 (high if regressed): a mutant logging the token on the refused-token path passed every booking test —
    only the success path was checked. Every failure now: a 401, a 403, a redirect, a 429, a 5xx and a Calendly that
    never answers (the verification's deadline, ``VERIFY_DEADLINE_S``) — each with a JWT, which the log scrubber would
    mask on its own (``redact._JWT``), and with a token of another shape the route takes, which only the code's never
    saying it keeps out of a log."""
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(booking_routes, "VERIFY_DEADLINE_S", 0.5)
    answers: dict[str, httpx.Response] = {}
    transport, _seen = hanging_calendly(answers, {})
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    ((invitee, _ref),) = reported(client, s, 1)
    if failure != "hang":
        answers[invitee] = httpx.Response(failure, headers={"Location": "https://evil.example/"},
                                          json={"echo": "Bearer " + calendly_token()})
    token = calendly_token() if shape == "jwt" else _opaque_token()
    assert booking.calendly_token_ok(token)
    answer = verify(client, s, token)
    expected = {401: 400, 403: 200}.get(failure, 503)
    assert answer.status_code == expected, answer.text
    parts = [token, *token.split(".")[2:3]]
    for part in parts:
        assert part not in caplog.text and part not in answer.text
    client.app.state.workspaces.close_all()
    for path in client.app.state.settings.data_dir.rglob("*"):
        if path.is_file():
            blob = path.read_bytes()
            assert not [part for part in parts if part.encode() in blob], path


def test_a_wrong_owner_or_page_token_costs_the_guesser_a_miss_and_a_right_one_costs_nothing(scout):
    """BK-T: the owner-token and page-token misses were not pinned as charged — ``public_miss.ip`` is what bounds
    guessing on every public route. Mutants: ``scout_owner`` answering its 404 uncharged; ``booking_page`` refunding a
    miss."""
    client = serve(scout)
    s, other = new_scout(client), new_scout(client, visitor="198.51.100.42")
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    visitor = "203.0.113.40"
    wrong = {**CSRF, "X-Phiuto-Delete": other["delete_token"], "X-Test-Client": visitor}
    right = {**owner(s), "X-Test-Client": visitor}
    base = f"/api/public/runs/{s['id']}/booking"
    guesses = [lambda h: client.put(base, json={"url": LINK}, headers=h),
               lambda h: client.post(f"{base}/verify", json={"calendly_token": calendly_token()}, headers=h),
               lambda h: client.get(base, headers=h), lambda h: client.delete(base, headers=h)]
    start = left(client, "public_miss.ip", visitor)
    for n, guess in enumerate(guesses, 1):
        assert guess(wrong).content == NOT_FOUND
        assert left(client, "public_miss.ip", visitor) == start - n
    for n, ask in enumerate((lambda: client.get("/api/public/book/" + "c" * 32, headers={"X-Test-Client": visitor}),
                             lambda: report(client, "c" * 32, visitor=visitor)), len(guesses) + 1):
        assert ask().content == NOT_FOUND
        assert left(client, "public_miss.ip", visitor) == start - n
    spent = left(client, "public_miss.ip", visitor)
    assert client.get(f"/api/public/book/{token}", headers={"X-Test-Client": visitor}).status_code == 200
    for guess in guesses:                   # the owner's own: set, check, read, and revoke last
        assert guess(right).status_code in {200, 204}
    assert left(client, "public_miss.ip", visitor) == spent, "a token that opens something costs nothing"


def test_every_booking_answer_is_no_store(scout):
    """BK-T: ``no-store`` was pinned on the PUT's answer only; the share read, the owner's read, the verification, the
    page and its report carry a prospect's company, a status or a page address as well."""
    transport, _seen, _refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    answers = [client.get(f"/api/public/runs/{s['id']}/booking"),
               client.get(f"/api/public/runs/{s['id']}/booking", headers=owner(s)),
               client.get(f"/api/public/book/{token}"), report(client, token), verify(client, s),
               client.delete(f"/api/public/runs/{s['id']}/booking", headers=owner(s))]
    assert [answer.headers.get("cache-control") for answer in answers] == ["no-store"] * len(answers)


def test_the_verifications_deadline_ends_a_call_calendly_never_answers_and_keeps_what_it_did(scout, monkeypatch):
    """BK-T: ``VERIFY_DEADLINE_S`` was never exercised — a Calendly that answers nothing held the owner's request until
    the client's own ten seconds a call, twenty times over. Past the deadline the check ends: the pages answered keep
    their verdicts; nothing answered is 503 ``calendly_unavailable``. Mutant: the deadline removed."""
    monkeypatch.setattr(booking_routes, "VERIFY_DEADLINE_S", 0.5)
    refs: dict[str, str] = {}
    transport, seen = hanging_calendly({}, refs)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    (answered, answered_ref), _hung, _third = reported(client, s)
    refs[answered] = answered_ref
    began = time.monotonic()
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (200, {"checked": 1, "verified": 1, "not_confirmed": 0, "left": 2})
    assert time.monotonic() - began < 5 and len(seen) == 2
    del refs[answered]
    other = new_scout(client, visitor="198.51.100.43")
    put_link(client, other)
    reported(client, other, 1)
    hung = verify(client, other, visitor="203.0.113.44")
    assert (hung.status_code, hung.json()["code"], hung.headers["retry-after"]) == (503, "calendly_unavailable", "60")


def test_calendly_out_of_reach_is_asked_once_the_client_is_closed_and_the_owner_told_to_wait_a_minute(
        scout, monkeypatch):
    """BK-T: "one upstream call then stop", the client closed, and ``Retry-After: 60`` were each unpinned. Mutants: the
    loop going on past a 429; ``aclose`` removed; another wait."""
    made = []
    real = deps.calendly_client
    monkeypatch.setattr(deps, "calendly_client", lambda request: made.append(real(request)) or made[-1])
    transport, seen, _refs = calendly(default=429)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    reported(client, s)
    answer = verify(client, s)
    assert (answer.status_code, answer.json()["code"]) == (503, "calendly_unavailable")
    assert answer.headers["retry-after"] == "60" and len(seen) == 1
    assert len(made) == 1 and made[0]._client.is_closed


def test_pages_nobody_checked_yet_are_asked_before_pages_calendly_did_not_confirm(scout):
    """BK-T: the waiting order was unpinned: a page reported since the last check is asked before one Calendly already
    did not confirm, so a check cut short by its bounds spends them on the news first. Mutant: the order dropped."""
    transport, seen, _refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    tokens = list(page_tokens(owner_links(client, s)).values())
    for n in (0, 1):
        report(client, tokens[n], report_ids(n))
    assert verify(client, s).json()["not_confirmed"] == 2
    report(client, tokens[2], report_ids(2))
    seen.clear()
    assert verify(client, s, visitor="203.0.113.45").json()["checked"] == 3
    assert [request.url.path.rsplit("/", 1)[-1] for request in seen] == [
        report_ids(n)["invitee_uri"].rsplit("/", 1)[-1] for n in (2, 0, 1)]


def test_revoking_is_charged_to_the_owners_link_changes(scout):
    """BK-T: the DELETE's scope was unpinned: a revocation writes the workspace and the control plane as a PUT does, so
    both spend ``booking_owner.ip``. Mutant: another scope on the DELETE."""
    client = serve(scout)
    s = new_scout(client)
    put_link(client, s)
    limit, _ = auth.rate_limit("booking_owner.ip")
    headers = {**owner(s), "X-Test-Client": "203.0.113.46"}
    for n in range(limit):
        assert client.delete(f"/api/public/runs/{s['id']}/booking", headers=headers).status_code == 204, n
    assert client.delete(f"/api/public/runs/{s['id']}/booking", headers=headers).status_code == 429
    assert put_link(client, s, **{"X-Test-Client": "203.0.113.46"}).status_code == 429, "one allowance for both"


def test_a_page_of_a_scout_past_its_retention_stays_shut_whatever_other_scout_is_live(tmp_path):
    """BK-T: the retention JOIN was unpinned — every test had one scout, so a join that matched ANY scout's row, or no
    horizon at all, passed. A page opens only through ITS scout's row, inside the horizon, and says its scout's start
    and its share token's hash (what the scout's allowances are keyed by). Mutants: ``ON p.run_id=b.run_id`` dropped;
    the horizon dropped."""
    clock = Clock(datetime(2030, 1, 1, tzinfo=timezone.utc))
    control = ControlPlane(tmp_path / "control.sqlite3", "x" * 40, clock=clock)
    control.add_public_run("0" * 12, "1" * 12)
    clock.advance(days=40)
    share, _delete = control.add_public_run("2" * 12, "3" * 12)
    control.add_booking_tokens("0" * 12, "1" * 12, {"l1": "a" * 32})
    control.add_booking_tokens("2" * 12, "3" * 12, {"l1": "b" * 32})
    horizon = (clock() - timedelta(days=30)).isoformat(timespec="seconds")
    assert control.booking_page("a" * 32, started_since=horizon) is None
    found = control.booking_page("b" * 32, started_since=horizon)
    assert found == ("3" * 12, "2" * 12, "l1", control.public_run_started("2" * 12),
                     hashlib.sha256(share.encode()).hexdigest())
    assert found[4] == deps.scout_key(share)


def test_no_page_is_kept_for_a_scout_removed_meanwhile(scout):
    """BK-T: ``issue_booking_tokens`` on a removed scout was unpinned: a link set in the moment its scout is removed
    keeps no page in either store, and answers the scout as gone. Mutant: the removed-scout check dropped."""
    client = serve(scout)
    s = new_scout(client)
    ref, runs = scout_ref(client, s), client.app.state.runs
    control_of(client).remove_public_run(ref.run_id, ref.workspace_id, actor="test", reason="takedown")
    assert runs.issue_booking_tokens(ref.run_id, ref.workspace_id, {"l1": "c" * 32}) is None
    with pytest.raises(ScoutGone):
        client.portal.call(client.app.state.public.set_booking, s["delete_token"], ref, BookingLink("calendly", LINK),
                           ["l1"])
    assert booking_token_rows(client) == []
    with client.app.state.workspaces.reading(ref.workspace_id) as store:
        assert store.booking_pages(ref.run_id) == [] and store.booking_link(ref.run_id) is None


def test_every_workspace_query_of_a_page_names_its_run(tmp_path):
    """BK-T: ``run_id`` scoping in the workspace's queries was unpinned — a public scout's workspace holds one run, so
    no route test could tell. Two runs in one store: nothing asked of one run reads or changes the other's pages.
    Mutants: ``run_id=?`` dropped from the page read, the report, the verdicts or the revocation."""
    store = Store(tmp_path / "phiuto.sqlite3")
    store.set_booking("a" * 12, "calendly", LINK, [("l1", "AbCdEfGh_-123456", "f" * 64)])
    store.set_booking("b" * 12, "calendly", LINK, [("l1", "BbCdEfGh_-123456", "e" * 64)])
    assert store.report_booking("b" * 12, "l1", "e" * 64, "inv-b")["status"] == "reported_unverified"
    assert store.booking_page("a" * 12, "l1", "e" * 64) is None
    assert store.booking_page("a" * 12, "l1", "e" * 64, opening=True) is None
    assert store.report_booking("a" * 12, "l1", "e" * 64, "inv-a") is None
    assert store.booking_verdicts("a" * 12, {"BbCdEfGh_-123456": True}) == 0
    assert store.revoke_booking("a" * 12) == 1
    (page,) = store.booking_pages("b" * 12)
    assert (page["status"], page["invitees"], page["report_count"]) == ("reported_unverified", ["inv-b"], 1)
    assert store.booking_link("b" * 12) is not None and store.booking_pages("a" * 12) == []
    store.close()
