"""Booking links over HTTP (K1; ledger Ruling 77): the owner sets the seller's link on a finished scout, every lead gets
a booking page of its own, the share link reads them, a prospect opens one by its own token, the prospect's browser
reports a booking (labelled unverified everywhere), and the owner may check reported Calendly bookings with a personal
access token that is used once and kept nowhere.

Offline: a stand-in engine that writes a finished scout at once, the supervisor, the control plane and the workspaces
for real, and Calendly's API as a ``MockTransport``. Every address is from the documentation ranges."""

from __future__ import annotations

import ast
import asyncio
import csv
import hashlib
import inspect
import io
import json
import logging
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

import httpx
import pytest
from fastapi.routing import APIRoute
from starlette.testclient import TestClient

from phiuto import auth, booking, publicview
from phiuto.api import bodies, deps
from phiuto.api import booking as booking_routes
from phiuto.auth import RateLimiter
from phiuto.booking import BookingLink
from phiuto.config import Settings
from phiuto.control import ControlPlane
from phiuto.engine import RunHandle
from phiuto.hosting import HostingConfigError, load_hosting
from phiuto.models import (BuyingRole, Company, Evidence, GoalSpec, Lead, ModelField, ProductModel, RunOptions,
                           RunResult, Signal)
from phiuto.publicplane import Booking, BookingPage, OpenedPage, ScoutGone, ScoutRef
from phiuto.store import Store
from phiuto.tenancy import finish_scout_removal
from tests.conftest import CSRF, FakeClock
from tests.test_booking import EVENT, INVITEE, calendly_token
from tests.test_public_api import NOT_FOUND, VISITOR, FakePlane, Forbidden, finish, scout  # noqa: F401 (fixture)
from tests.test_public_mode import ENV, Clock, held, public_config

LINK = "https://calendly.com/anna/30min"
SITE_ORIGIN = "http://localhost:3000"
NAMES = ("Anna Svensson", "Erik Berg", "Svensson", "anna-svensson", "erik.berg@")
BOOK_PATH = "/scout/book"
PAGE = f"{BOOK_PATH}#t="


def ev(url: str, quote: str = "") -> Evidence:
    return Evidence(url=url, quote=quote, grounded=True, source_kind="press")


def lead(n: int, name: str, signals: list[Signal]) -> Lead:
    lead_id = f"a{n:011x}"          # an engine id is 12 hex; one of only digits reads as a phone number to the net
    return Lead(id=lead_id, status="company_only", rank=n,
                company=Company(id=f"c{n}", name=name, domain=f"co{n}.example", website=f"https://co{n}.example/"),
                signals=signals)


def leads(count: int = 3) -> list[Lead]:
    """The first lead's strongest confirmed signal names someone (its words withheld, its address cut to the host) and
    a weaker one is the other way round; the second's only signal is unconfirmed; the rest have none."""
    first = lead(1, "Acme Stål AB", [
        Signal(type="expansion", summary="Anna Svensson opens a new plant in Köping", strength=0.8, verified=True,
               date="2026-09-20", age_days=10,
               evidence=[ev("https://news.example/anna-svensson-oppnar-fabrik", "Anna Svensson öppnar")]),
        Signal(type="hiring_relevant_role", summary="Hiring a sustainability lead", strength=0.5, verified=True,
               date="2026-09-25", evidence=[ev("https://co1.example/jobs/42", "Vi söker")]),
        Signal(type="leadership_change", summary="Erik Berg appointed CFO", strength=0.9, verified=True,
               evidence=[ev("https://news.example/erik-berg")])])
    second = lead(2, "Beta Verkstad AB", [
        Signal(type="funding", summary="Raised a round", strength=0.9, verified=False,
               evidence=[ev("https://news.example/beta")])])
    rest = [lead(n, f"Company {n} AB", []) for n in range(3, count + 1)]
    return [first, second, *rest][:count]


class FinishedEngine:
    """A scout that is done the moment it starts: its row holds a seller model, a goal and ``n`` leads — whose engine
    ids are only digits with ``digits`` (its own test's: that shape is also a phone number's)."""

    def __init__(self, settings: Settings, store: Store, n: int = 3, digits: bool = False) -> None:
        self.store, self.handles, self.n, self.digits = store, {}, n, digits

    def start(self, website: str, options: RunOptions) -> str:
        run_id = uuid.uuid4().hex[:12]
        self.store.create_run(run_id, website, options.model_dump())
        model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                             offer=ModelField(value="ESG reporting software", status="stated"),
                             category=ModelField(value="Sustainability software"))
        goal = GoalSpec(statement="Find companies", persona=[BuyingRole(function="Sustainability",
                                                                         titles=["Hållbarhetschef"])])
        found = leads(self.n)
        if self.digits:
            found = [item.model_copy(update={"id": f"46{n:010d}"}) for n, item in enumerate(found, 1)]
        result = RunResult(leads=found, people=False)
        self.store.update_run(run_id, status="done", stage="deliver", model_json=model.model_dump(),
                              goal_json=goal.model_dump(), result_json=result.model_dump())
        self.handles[run_id] = RunHandle(run_id=run_id, task=asyncio.ensure_future(asyncio.sleep(0)))
        return run_id

    def cancel(self, run_id: str) -> bool:
        return self.handles[run_id].task.cancel()


def finished(n: int = 3, *, digits: bool = False):
    return lambda settings, store: FinishedEngine(settings, store, n, digits)


def serve(scout, n: int = 3, **state: Any) -> TestClient:
    state.setdefault("engine_factory", finished(n))
    state.setdefault("limiter", RateLimiter(clock=FakeClock()))
    return scout(**state)


def new_scout(client: TestClient, visitor: str = VISITOR) -> dict[str, str]:
    answer = client.post("/api/public/runs", json={"website": "nordlys.example"},
                         headers={**CSRF, "X-Test-Client": visitor})
    assert answer.status_code == 201, answer.text
    body = answer.json()
    finish(client, body["id"])
    return body


def owner(s: dict[str, str], **more: str) -> dict[str, str]:
    return {**CSRF, "X-Phiuto-Delete": s["delete_token"], **more}


def put_link(client: TestClient, s: dict[str, str], url: str = LINK, **headers: str) -> httpx.Response:
    return client.put(f"/api/public/runs/{s['id']}/booking", json={"url": url}, headers=owner(s, **headers))


def links(client: TestClient, s: dict[str, str]) -> dict[str, Any]:
    """What the SHARE link reads: each lead's status and label, the counts — never a page's address (K1g M1)."""
    answer = client.get(f"/api/public/runs/{s['id']}/booking")
    assert answer.status_code == 200, answer.text
    return answer.json()


def owner_links(client: TestClient, s: dict[str, str]) -> dict[str, Any]:
    """What the OWNER reads (the delete token beside the share token): the same, with each page's address."""
    answer = client.get(f"/api/public/runs/{s['id']}/booking", headers=owner(s))
    assert answer.status_code == 200, answer.text
    return answer.json()


def no_link() -> dict[str, Any]:
    return {"provider": "", "url": "", "links": [], "counts": dict.fromkeys(booking.STATUSES, 0)}


def page_tokens(body: dict[str, Any]) -> dict[str, str]:
    return {item["lead_id"]: item["page_url_path"].removeprefix(PAGE) for item in body["links"]}


def report_ids(n: int = 0) -> dict[str, str]:
    invitee = INVITEE[:-4] + f"{n:04x}"
    return {"event_uri": f"https://api.calendly.com/scheduled_events/{EVENT}",
            "invitee_uri": f"https://api.calendly.com/scheduled_events/{EVENT}/invitees/{invitee}"}


def report(client: TestClient, token: str, ids: Any = None, provider: str = "calendly", visitor: str = VISITOR,
           **extra: Any) -> httpx.Response:
    body = {"provider": provider, "ids": report_ids() if ids is None else ids, **extra}
    return client.post(f"/api/public/book/{token}/report", json=body, headers={**CSRF, "X-Test-Client": visitor})


def verify(client: TestClient, s: dict[str, str], token: str | None = None, visitor: str = VISITOR) -> httpx.Response:
    return client.post(f"/api/public/runs/{s['id']}/booking/verify",
                       json={"calendly_token": token or calendly_token()},
                       headers=owner(s, **{"X-Test-Client": visitor}))


def control_of(client: TestClient) -> ControlPlane:
    return client.app.state.control


def booking_token_rows(client: TestClient) -> list[dict[str, str]]:
    rows = control_of(client)._all("SELECT * FROM booking_tokens ORDER BY rowid")
    return [dict(row) for row in rows]


def scout_ends(client: TestClient, s: dict[str, str], days: int = 30) -> str:
    """When the scout ends — its start plus ``days`` of retention — as a page's ``expires_at`` says it."""
    _ws_id, run_id = client.app.state.runs.public_lookup(s["id"])
    started = control_of(client)._one("SELECT created_at FROM public_runs WHERE run_id=?", (run_id,))["created_at"]
    return (datetime.fromisoformat(started) + timedelta(days=days)).isoformat(timespec="seconds")


def workspace_rows(client: TestClient, s: dict[str, str], table: str = "bookings") -> list[dict[str, Any]]:
    ws_id, run_id = client.app.state.runs.public_lookup(s["id"])
    with client.app.state.workspaces.reading(ws_id) as store:
        return [dict(row) for row in store._all(f"SELECT * FROM {table} WHERE run_id=? ORDER BY rowid", (run_id,))]


# ── 1. the owner sets a link; every lead gets a page; the share link reads them ──


def test_the_owner_sets_a_link_and_every_lead_gets_a_page_the_share_link_reads_the_status_of(scout):
    client = serve(scout)
    s = new_scout(client)
    assert links(client, s) == owner_links(client, s) == no_link(), "a scout starts with no booking link"

    answer = put_link(client, s, "  https://Calendly.com/anna/30min/?hide_gdpr_banner=1#x  ")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert set(body) == {"provider", "url", "links", "counts"}
    assert (body["provider"], body["url"]) == ("calendly", LINK), "stored as rebuilt, the seller's query dropped"
    run = client.get(f"/api/public/runs/{s['id']}").json()
    assert [item["lead_id"] for item in body["links"]] == [lead["id"] for lead in run["result"]["leads"]]
    for item in body["links"]:
        assert set(item) == {"lead_id", "page_url_path", "status", "label"}
        assert item["page_url_path"].startswith(PAGE) and len(item["page_url_path"]) == len(PAGE) + 32
        assert (item["status"], item["label"]) == ("issued", booking.STATUS_LABELS["issued"])
    assert body["counts"] == {**dict.fromkeys(booking.STATUSES, 0), "issued": 3}
    tokens = page_tokens(body)
    assert len(set(tokens.values())) == 3
    assert s["id"] not in tokens.values() and s["delete_token"] not in tokens.values()
    assert owner_links(client, s) == body, "the owner reads the same pages again"
    # the share link reads each lead's status and the counts — no page's address (K1g M1)
    assert links(client, s) == {**body, "links": [{key: value for key, value in item.items() if key != "page_url_path"}
                                                  for item in body["links"]]}
    assert answer.headers["cache-control"] == "no-store"

    # at rest: the SHA-256 of each page token, twice, and never a token
    rows = booking_token_rows(client)
    assert sorted(row["token_hash"] for row in rows) == sorted(booking.token_hash(t) for t in tokens.values())
    stored = workspace_rows(client, s)
    assert {row["token_hash"] for row in stored} == {booking.token_hash(t) for t in tokens.values()}
    for row in (*rows, *stored):
        assert not set(row.values()) & set(tokens.values()) and s["id"] not in row.values()
    ws_id, run_id = client.app.state.runs.public_lookup(s["id"])
    assert {(row["ws_id"], row["run_id"]) for row in rows} == {(ws_id, run_id)}
    assert not [key for row in rows for key in row if "expire" in key], "a page ends with its scout: no end of its own"
    assert workspace_rows(client, s, "booking_links")[0] | {"created_at": ""} == {
        "run_id": run_id, "provider": "calendly", "url": LINK, "created_at": ""}


@pytest.mark.parametrize(("url", "code"), [("http://calendly.com/anna/30min", "booking_link_scheme"),
                                           ("https://calendly.com.evil.tld/anna/30min", "booking_link_host"),
                                           ("https://calendly.com/api/v2", "booking_link_path"),
                                           ("https://calendly.com/anna", "booking_link_landing"),
                                           ("https://calendly.com/" + "a" * 600, "booking_link_length")])
def test_a_link_that_is_refused_says_why_in_the_vocabularys_words_and_stores_nothing(scout, url, code):
    client = serve(scout)
    s = new_scout(client)
    answer = put_link(client, s, url)
    assert (answer.status_code, answer.json()) == (400, {"detail": publicview.PUBLIC_VOCAB[code], "code": code})
    assert "evil" not in answer.text and "anna" not in answer.text
    assert booking_token_rows(client) == [] and links(client, s)["links"] == []


@pytest.mark.parametrize("body", [{"url": 42}, {"url": None}, {}, ["https://calendly.com/anna/30min"], "x"])
def test_a_body_that_is_not_a_link_is_refused_before_the_token_is_read(scout, body):
    client = serve(scout)
    s = new_scout(client)
    bad = {"detail": publicview.PUBLIC_VOCAB["bad_body"], "code": "bad_body"}
    answer = client.put(f"/api/public/runs/{s['id']}/booking", json=body, headers=owner(s))
    assert (answer.status_code, answer.json()) == (400, bad)
    raw = client.put(f"/api/public/runs/{s['id']}/booking", content=b"{not json", headers=owner(s))
    assert (raw.status_code, raw.json()) == (400, bad)
    big = client.put(f"/api/public/runs/{s['id']}/booking", json={"url": LINK, "pad": "x" * 5000}, headers=owner(s))
    assert (big.status_code, big.json()) == (413, {"detail": publicview.PUBLIC_VOCAB["body_too_large"],
                                                   "code": "body_too_large"})


def test_a_live_scout_takes_no_booking_link_until_it_has_finished(scout):
    client = serve(scout, engine_factory=held())
    answer = client.post("/api/public/runs", json={"website": "nordlys.example"}, headers=CSRF)
    s = answer.json()
    put = put_link(client, s)
    assert (put.status_code, put.json()) == (409, {"detail": publicview.PUBLIC_VOCAB["booking_scout_live"],
                                                   "code": "booking_scout_live"})
    assert booking_token_rows(client) == [] and links(client, s) == no_link()
    assert workspace_rows(client, s, "booking_links") == []


def test_changing_the_link_keeps_every_page_and_its_token(scout):
    client = serve(scout)
    s = new_scout(client)
    first = page_tokens(put_link(client, s).json())
    changed = put_link(client, s, "https://meetings.hubspot.com/anna")
    assert changed.status_code == 200 and changed.json()["provider"] == "hubspot"
    assert page_tokens(changed.json()) == first, "a page sent to a prospect keeps working with the new link"
    token = next(iter(first.values()))
    page = client.get(f"/api/public/book/{token}").json()
    assert (page["provider"], page["url"]) == ("hubspot", "https://meetings.hubspot.com/anna")
    assert len(booking_token_rows(client)) == 3, "no page was minted twice"


# ── 2. owner, share and foreign tokens: one 404 ──────────────────────────────


def test_owner_share_and_page_tokens_open_only_what_they_are_for_and_every_miss_is_the_same_404(scout):
    client = serve(scout)
    s, other = new_scout(client), new_scout(client, visitor="198.51.100.7")
    tokens = page_tokens(put_link(client, s).json())
    others = page_tokens(put_link(client, other).json())
    page, foreign_page = next(iter(tokens.values())), next(iter(others.values()))
    before = (links(client, s), booking_token_rows(client), workspace_rows(client, s))
    probes: list[tuple[str, str, dict[str, Any]]] = []
    for token in ("not-a-token", "a" * 32, s["delete_token"], page, other["id"]):
        wrong = {**CSRF, "X-Phiuto-Delete": s["delete_token"]} if token != s["delete_token"] else CSRF
        if token != other["id"]:
            probes.append(("GET", f"/api/public/runs/{token}/booking", {}))
        probes += [("PUT", f"/api/public/runs/{token}/booking", {"json": {"url": LINK}, "headers": wrong}),
                   ("DELETE", f"/api/public/runs/{token}/booking", {"headers": wrong}),
                   ("POST", f"/api/public/runs/{token}/booking/verify",
                    {"json": {"calendly_token": calendly_token()}, "headers": wrong})]
    # the share token without the delete token, or with another scout's, or with its own page token
    for delete in ("", other["delete_token"], page, s["id"]):
        headers = {**CSRF, "X-Phiuto-Delete": delete}
        probes += [("PUT", f"/api/public/runs/{s['id']}/booking", {"json": {"url": LINK}, "headers": headers}),
                   ("DELETE", f"/api/public/runs/{s['id']}/booking", {"headers": headers}),
                   ("POST", f"/api/public/runs/{s['id']}/booking/verify",
                    {"json": {"calendly_token": calendly_token()}, "headers": headers})]
    # a booking page is opened by its own token only: never the share token, the delete token or a guess
    for token in (s["id"], s["delete_token"], "b" * 32, "not-a-token", page[:31], page.upper()):
        probes += [("GET", f"/api/public/book/{token}", {}),
                   ("POST", f"/api/public/book/{token}/report",
                    {"json": {"provider": "calendly", "ids": report_ids()}})]
    for n, (method, url, kwargs) in enumerate(probes):
        headers = {**CSRF, **kwargs.pop("headers", {}), "X-Test-Client": f"192.0.2.{n % 200 + 1}"}
        answer = client.request(method, url, headers=headers, **kwargs)
        assert (answer.status_code, answer.content) == (404, NOT_FOUND), (method, url, answer.text)
    assert (links(client, s), booking_token_rows(client), workspace_rows(client, s)) == before
    # a foreign scout's page opens that scout's booking, never this one's
    assert client.get(f"/api/public/book/{foreign_page}").json()["prospect"]["company"] == "Acme Stål AB"
    assert workspace_rows(client, s)[0]["status"] == "issued"


# ── 3. the booking page ──────────────────────────────────────────────────────


def test_a_booking_page_says_who_is_asking_and_why_now_and_marks_itself_opened(scout):
    client = serve(scout)
    s = new_scout(client)
    tokens = page_tokens(put_link(client, s).json())
    lead_ids = list(tokens)
    answer = client.get(f"/api/public/book/{tokens[lead_ids[0]]}")
    assert answer.status_code == 200, answer.text
    page = answer.json()
    assert set(page) == {"provider", "url", "ref", "embed_url", "expires_on", "seller", "prospect", "status", "label"}
    assert (page["provider"], page["url"]) == ("calendly", LINK)
    assert page["seller"] == {"name": "Nordlys", "offer": "ESG reporting software"}
    # the strongest CONFIRMED signal (the site's highlighter); its words named someone, so the type's own words stand
    # in, and its address — whose path names her — keeps its host
    assert page["prospect"] == {"company": "Acme Stål AB", "why_now": "Expansion reported",
                                "source_url": "https://news.example/", "source_date": "2026-09-20"}
    stored = workspace_rows(client, s)[0]
    assert page["ref"] == stored["ref"] and len(page["ref"]) == 16
    assert page["embed_url"] == booking.embed_url(BookingLink("calendly", LINK), ref=page["ref"],
                                                  embed_domain="localhost:3000")
    assert (page["status"], page["label"]) == ("opened", booking.STATUS_LABELS["opened"])
    # a page ends when its scout does — said as a day, never the moment the scout started (K1g LOW g)
    assert page["expires_on"] == scout_ends(client, s)[:10]
    assert stored["status"] == "opened" and stored["updated_at"]
    opened_at = stored["updated_at"]
    assert client.get(f"/api/public/book/{tokens[lead_ids[0]]}").status_code == 200
    assert workspace_rows(client, s)[0]["updated_at"] == opened_at, "the first opening is the one kept"
    assert [item["status"] for item in links(client, s)["links"]] == ["opened", "issued", "issued"]
    assert links(client, s)["counts"] == {**dict.fromkeys(booking.STATUSES, 0), "issued": 2, "opened": 1}
    # an unconfirmed signal is no reason to call; a company with none has none
    second = client.get(f"/api/public/book/{tokens[lead_ids[1]]}").json()["prospect"]
    assert second == {"company": "Beta Verkstad AB", "why_now": "", "source_url": "", "source_date": ""}


@pytest.mark.parametrize("origin", ["http://[::1]:3000", "https://[2001:db8::1]"])
def test_a_site_whose_host_calendly_cannot_be_told_opens_calendly_in_a_new_tab_never_a_500(scout, origin):
    """K1 review M-3: an IPv6-literal PHIUTO_CLIENT_ORIGIN — which boots — made every framed page a 500, since the
    frame's ``embed_domain`` cannot name it. Such a page now opens Calendly in a new tab, its ref still in
    ``utm_content``. K1f item 4, the simpler of the two: nothing in public mode needs a host Calendly can frame, so
    that origin is NOT refused at boot — one rule, where the page is built."""
    client = serve(scout, hosting=public_config(client_origin=origin))
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    answer = client.get(f"/api/public/book/{token}")
    assert answer.status_code == 200, answer.text
    page = answer.json()
    assert "embed_url" not in page and (page["provider"], page["url"]) == ("calendly", LINK)
    assert page["linkout_url"] == booking.linkout_url(BookingLink("calendly", LINK), page["ref"])
    assert load_hosting({**ENV, "PHIUTO_CLIENT_ORIGIN": origin}).client_origin == origin


def test_a_lead_whose_engine_id_is_all_digits_keeps_its_page_and_its_prospect(scout):
    """K1 report Concern 2, K1 review note "All-digit lead ids" — the net is 5a's (``publicview``'s contact net): a
    12-hex engine id of only digits (about 0.4 % of ids) has a phone number's shape, and the net withheld it, so the
    lead lost its ``id`` in every public view, its booking page showed no prospect and the site could not match its
    link row to it. Pinned here for the booking surfaces."""
    client = serve(scout, engine_factory=finished(3, digits=True))
    s = new_scout(client)
    ids = [lead["id"] for lead in client.get(f"/api/public/runs/{s['id']}").json()["result"]["leads"]]
    assert ids == ["460000000001", "460000000002", "460000000003"]
    tokens = page_tokens(put_link(client, s).json())
    assert list(tokens) == ids
    page = client.get(f"/api/public/book/{tokens[ids[0]]}").json()
    assert page["prospect"]["company"] == "Acme Stål AB" and page["prospect"]["why_now"] == "Expansion reported"


def test_a_provider_that_is_not_framed_opens_in_a_new_tab(scout):
    client = serve(scout)
    s = new_scout(client)
    tokens = page_tokens(put_link(client, s, "https://cal.com/anna/30min").json())
    page = client.get(f"/api/public/book/{next(iter(tokens.values()))}").json()
    assert "embed_url" not in page and page["provider"] == "calcom"
    assert page["linkout_url"] == f"https://cal.com/anna/30min?metadata%5Bphiuto_ref%5D={page['ref']}"


def test_no_booking_answer_carries_a_prospects_name_or_address_and_no_row_has_a_place_for_one(scout):
    client = serve(scout)
    s = new_scout(client)
    set_answer = put_link(client, s).json()
    token = next(iter(page_tokens(set_answer).values()))
    answers = [set_answer, links(client, s), owner_links(client, s), client.get(f"/api/public/book/{token}").json(),
               report(client, token).json()]
    for answer in answers:
        text = json.dumps(answer, ensure_ascii=False)
        for name in NAMES:
            assert name not in text, name
        assert not {k for k in _keys(answer)} & {"email", "invitee", "invitees", "first_name", "last_name", "person",
                                                 "profile_url", "provider_event", "provider_invitee", "token_hash",
                                                 "run_id", "ws_id", "workspace_id", "scout_key"}
    assert _keys(answers[3]) == {"provider", "url", "ref", "embed_url", "expires_on", "seller", "prospect", "status",
                                 "label", "name", "offer", "company", "why_now", "source_url", "source_date"}
    ws_id, _run = client.app.state.runs.public_lookup(s["id"])
    with client.app.state.workspaces.reading(ws_id) as store:
        for table in ("bookings", "booking_links"):
            names = {row["name"] for row in store._all(f"PRAGMA table_info({table})")}
            assert not {n for n in names if "name" in n or "mail" in n}, (table, names)
    names = {row["name"] for row in control_of(client)._all("PRAGMA table_info(booking_tokens)")}
    assert names == {"token_hash", "ws_id", "run_id", "lead_id", "created_at"}


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for item in value for k in _keys(item)}
    return set()


# ── 4. the prospect's browser reports a booking ──────────────────────────────


def test_a_report_is_unverified_everywhere_each_invitee_is_kept_once_and_a_replay_is_counted(scout):
    client = serve(scout)
    s = new_scout(client)
    tokens = page_tokens(put_link(client, s).json())
    token = next(iter(tokens.values()))
    first = report(client, token, report_ids(1))
    assert (first.status_code, first.json()) == (200, {"status": "reported_unverified",
                                                       "label": "Reported by the prospect's browser — not verified."})
    again = report(client, token, report_ids(2))
    assert again.status_code == 200 and again.json()["status"] == "reported_unverified"
    replay = report(client, token, report_ids(1))
    assert replay.status_code == 200 and replay.json()["status"] == "reported_unverified"
    row = workspace_rows(client, s)[0]
    assert row["report_count"] == 3 and row["updated_at"]
    # each invitee once, in the order reported (K1g M1.3: the first report no longer pins the page)
    assert json.loads(row["invitees"]) == [report_ids(1)["invitee_uri"], report_ids(2)["invitee_uri"]]
    listed = links(client, s)["links"][0]
    assert (listed["status"], listed["label"]) == ("reported_unverified", booking.REPORTED)
    assert client.get(f"/api/public/book/{token}").json()["label"] == booking.REPORTED
    assert [r["status"] for r in workspace_rows(client, s)[1:]] == ["issued", "issued"], "one page, one report"


@pytest.mark.parametrize("change", ["other_provider", "bad_uri", "mismatch", "not_object", "oversized_ids",
                                    "no_provider"])
def test_a_report_that_does_not_fit_the_page_is_refused_and_changes_nothing(scout, change):
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    ids = report_ids()
    if change == "other_provider":
        answer = report(client, token, provider="hubspot")
    elif change == "bad_uri":
        answer = report(client, token, {**ids, "event_uri": "https://evil.example/scheduled_events/12345678"})
    elif change == "mismatch":
        answer = report(client, token, {**ids, "event_uri": "https://api.calendly.com/scheduled_events/" + "0" * 36})
    elif change == "not_object":
        answer = report(client, token, [ids["event_uri"], ids["invitee_uri"]])
    elif change == "oversized_ids":
        answer = report(client, token, {**ids, "pad": "x" * 1100})
    else:
        answer = client.post(f"/api/public/book/{token}/report", json={"ids": ids}, headers=CSRF)
    assert (answer.status_code, answer.json()) == (400, {"detail": publicview.PUBLIC_VOCAB["booking_report_invalid"],
                                                         "code": "booking_report_invalid"})
    assert workspace_rows(client, s)[0]["status"] == "issued"


def test_a_report_on_a_link_out_page_is_refused_because_nothing_there_can_detect_a_booking(scout):
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s, "https://meetings.hubspot.com/anna").json()).values()))
    for provider in ("hubspot", "calendly"):
        answer = report(client, token, provider=provider)
        assert (answer.status_code, answer.json()["code"]) == (400, "booking_report_invalid")


def test_a_report_body_is_capped_and_must_be_json(scout):
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    big = report(client, token, pad="x" * 3000)
    assert (big.status_code, big.json()["code"]) == (413, "body_too_large")
    # a body that declares no length (sent in chunks) is measured as it arrives
    chunks = [json.dumps({"provider": "calendly", "ids": report_ids(), "pad": "x" * 3000}).encode()]
    chunked = client.post(f"/api/public/book/{token}/report", content=iter(chunks), headers=CSRF)
    assert "content-length" not in chunked.request.headers
    assert (chunked.status_code, chunked.json()["code"]) == (413, "body_too_large")
    nested = client.post(f"/api/public/book/{token}/report", content=b"[" * 1500 + b"]" * 1500, headers=CSRF)
    assert (nested.status_code, nested.json()["code"]) in {(400, "bad_body"), (413, "body_too_large")}
    junk = client.post(f"/api/public/book/{token}/report", content=b"\xff\xfe", headers=CSRF)
    assert (junk.status_code, junk.json()["code"]) == (400, "bad_body")


def test_reports_are_limited_per_page_and_per_address(scout):
    client = serve(scout, n=5)
    s = new_scout(client)
    tokens = list(page_tokens(put_link(client, s).json()).values())
    per_page, _ = auth.rate_limit("book_report.page")
    for n in range(per_page):
        assert report(client, tokens[0], visitor=f"198.51.100.{n + 1}").status_code == 200
    refused = report(client, tokens[0], visitor="198.51.100.99")
    assert refused.status_code == 429 and refused.headers["retry-after"]
    assert report(client, tokens[1], visitor="198.51.100.99").status_code == 200, "another page has its own cap"
    # one address, spread over four pages so no page's own cap is what stops it
    per_ip, _ = auth.rate_limit("book_report.ip")
    for n in range(per_ip):
        assert report(client, tokens[1 + n % 4], visitor="203.0.113.50").status_code == 200, n
    assert report(client, tokens[4], visitor="203.0.113.50").status_code == 429
    assert report(client, tokens[4], visitor="203.0.113.51").status_code == 200, "the page still takes reports"
    limiter = client.app.state.limiter
    assert not [key for key in limiter._scopes["book_report.page"] if key in tokens], "no page token is a key"
    # the route keys a page by its token's hash, and the limiter keeps the hash of that — as a share link's (".run")
    assert auth._bucket_key("book_report.page", "k") == auth._bucket_key("public_read.run", "k") != "k"


def test_booking_pages_are_limited_per_address(scout):
    client = serve(scout)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    limit, _ = auth.rate_limit("book_view.ip")
    for _ in range(limit):
        assert client.get(f"/api/public/book/{token}", headers={"X-Test-Client": "203.0.113.77"}).status_code == 200
    assert client.get(f"/api/public/book/{token}", headers={"X-Test-Client": "203.0.113.77"}).status_code == 429
    assert client.get(f"/api/public/book/{token}", headers={"X-Test-Client": "203.0.113.78"}).status_code == 200


def test_the_owners_link_changes_are_limited_per_address(scout):
    client = serve(scout)
    s = new_scout(client)
    limit, _ = auth.rate_limit("booking_owner.ip")
    for n in range(limit):
        assert put_link(client, s, **{"X-Test-Client": "203.0.113.60"}).status_code == 200, n
    assert put_link(client, s, **{"X-Test-Client": "203.0.113.60"}).status_code == 429
    stranger = client.put(f"/api/public/runs/{s['id']}/booking", json={"url": LINK},
                          headers={**CSRF, "X-Phiuto-Delete": "c" * 32, "X-Test-Client": "203.0.113.61"})
    assert stranger.status_code == 404
    assert put_link(client, s, **{"X-Test-Client": "203.0.113.61"}).status_code == 200, "a miss costs the owner nothing"


# ── 5. revocation, expiry, and the scout's own removal ───────────────────────


def test_revoking_kills_every_page_and_a_new_link_mints_new_ones(scout):
    client = serve(scout)
    s = new_scout(client)
    old = page_tokens(put_link(client, s).json())
    report(client, next(iter(old.values())))
    gone = client.delete(f"/api/public/runs/{s['id']}/booking", headers=owner(s))
    assert gone.status_code == 204
    for token in old.values():
        assert client.get(f"/api/public/book/{token}").content == NOT_FOUND
        assert report(client, token).content == NOT_FOUND
    assert links(client, s) == owner_links(client, s) == no_link()
    assert booking_token_rows(client) == [] and workspace_rows(client, s) == []
    assert workspace_rows(client, s, "booking_links") == []
    assert client.delete(f"/api/public/runs/{s['id']}/booking", headers=owner(s)).status_code == 204, "idempotent"
    fresh = page_tokens(put_link(client, s).json())
    assert set(fresh) == set(old) and not set(fresh.values()) & set(old.values())
    for token in old.values():
        assert client.get(f"/api/public/book/{token}").content == NOT_FOUND, "a revoked page never opens again"


def test_a_page_whose_control_row_outlived_a_revocation_still_opens_nothing(scout):
    """The workspace row names the page's token hash: a control row a failed revocation left behind resolves, and still
    opens nothing once the page was minted again."""
    client = serve(scout)
    s = new_scout(client)
    old = page_tokens(put_link(client, s).json())
    kept = booking_token_rows(client)
    client.delete(f"/api/public/runs/{s['id']}/booking", headers=owner(s))
    put_link(client, s)
    control = control_of(client)
    for row in kept:
        control._run("INSERT INTO booking_tokens(token_hash,ws_id,run_id,lead_id,created_at) VALUES(?,?,?,?,?)",
                     tuple(row[k] for k in ("token_hash", "ws_id", "run_id", "lead_id", "created_at")))
    for token in old.values():
        assert client.get(f"/api/public/book/{token}").content == NOT_FOUND


def test_booking_pages_expire_with_the_scouts_retention(scout):
    clock = Clock(datetime.now(timezone.utc))
    client = serve(scout, clock=clock)
    s = new_scout(client)
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    clock.advance(days=29, hours=23)
    assert client.get(f"/api/public/book/{token}").status_code == 200
    clock.advance(hours=2)
    assert client.get(f"/api/public/book/{token}").content == NOT_FOUND
    assert report(client, token).content == NOT_FOUND


def test_deleting_the_scout_takes_its_booking_rows_with_it(scout):
    client = serve(scout)
    s, other = new_scout(client), new_scout(client, visitor="198.51.100.7")
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    kept = page_tokens(put_link(client, other).json())
    assert client.delete(f"/api/public/runs/{s['id']}", headers=owner(s)).status_code == 204
    assert client.get(f"/api/public/book/{token}").content == NOT_FOUND
    ws_other, run_other = client.app.state.runs.public_lookup(other["id"])
    assert {row["run_id"] for row in booking_token_rows(client)} == {run_other}, "only the other scout's pages remain"
    assert len(booking_token_rows(client)) == len(kept)


def test_finish_scout_removal_removes_the_control_rows_and_the_workspace_rows(scout):
    client = serve(scout)
    s = new_scout(client)
    put_link(client, s)
    runs, workspaces, control = client.app.state.runs, client.app.state.workspaces, control_of(client)
    ws_id, run_id = runs.public_lookup(s["id"])
    workspaces.retire(ws_id)
    finish_scout_removal(workspaces, control, ws_id, run_id, reason="takedown")
    assert booking_token_rows(client) == []
    assert not (client.app.state.settings.data_dir / "ws" / ws_id).exists()


def test_a_page_lives_exactly_as_long_as_its_scout_when_the_operator_raises_the_retention(scout):
    """K1 review M-6: a page's end was fixed when it was minted, from the retention of that day — so after the operator
    raised PHIUTO_ANON_RETENTION_DAYS, the scout stayed readable while its pages answered 404 (and the daily purge
    deleted them). One rule now, read at read time: a page lives exactly as long as its scout."""
    clock = Clock(datetime.now(timezone.utc))
    client = serve(scout, clock=clock)
    s = new_scout(client)
    clock.advance(days=2)                   # the owner sets the link two days after the scout ran
    token = next(iter(page_tokens(put_link(client, s).json()).values()))
    assert client.get(f"/api/public/book/{token}").json()["expires_on"] == scout_ends(client, s, 30)[:10]
    client.app.state.hosting = client.app.state.runs.hosting = public_config(anon_retention_days=60)
    clock.advance(days=43)
    assert client.get(f"/api/public/runs/{s['id']}").status_code == 200, "the scout is still readable"
    page = client.get(f"/api/public/book/{token}")
    assert page.status_code == 200, page.text
    assert page.json()["expires_on"] == scout_ends(client, s, 60)[:10]
    assert report(client, token).status_code == 200
    assert control_of(client).purge_expired() == 0 and len(booking_token_rows(client)) == 3, \
        "the daily purge keeps a live scout's pages"
    clock.advance(days=15, hours=1)
    assert client.get(f"/api/public/runs/{s['id']}").content == NOT_FOUND
    assert client.get(f"/api/public/book/{token}").content == NOT_FOUND, "and ends with it"


def test_only_orphaned_booking_tokens_are_purged_a_scouts_pages_go_with_its_row(tmp_path):
    """A page has no end of its own (K1f): the daily purge takes the pages whose scout has no row — a link set in the
    moment its scout was being removed — and nothing by date; a scout's pages go with its row (``remove_public_run``,
    which the retention sweep and every removal go through)."""
    clock = Clock(datetime(2030, 1, 1, tzinfo=timezone.utc))
    control = ControlPlane(tmp_path / "control.sqlite3", "x" * 40, clock=clock)
    control.add_public_run("0" * 12, "1" * 12)
    control.add_booking_tokens("0" * 12, "1" * 12, {"l1": "a" * 32})
    control.add_booking_tokens("9" * 12, "8" * 12, {"l1": "b" * 32})        # no scout row
    assert control.purge_expired() == 1
    assert {r["run_id"] for r in control._all("SELECT run_id FROM booking_tokens")} == {"0" * 12}
    clock.advance(days=400)
    assert control.purge_expired() == 0, "never by a date of the page's own"
    assert control.remove_public_run("0" * 12, "1" * 12, actor="test", reason="retention")
    assert control._all("SELECT * FROM booking_tokens") == []


def test_a_page_opens_while_its_scout_is_inside_the_retention_horizon_and_says_when_its_scout_started(tmp_path):
    """One condition (K1f): the scout's start inside the horizon the caller reads now. The page's end is its scout's,
    which the caller derives from that start (``tenancy.Runs.booking_lookup``), so a retention changed later moves
    both at once — shortened or raised."""
    clock = Clock(datetime(2030, 1, 1, tzinfo=timezone.utc))
    control = ControlPlane(tmp_path / "control.sqlite3", "x" * 40, clock=clock)
    share, _delete = control.add_public_run("0" * 12, "1" * 12)
    clock.advance(days=3)                   # the link is set later: its pages count from the scout's start
    control.add_booking_tokens("0" * 12, "1" * 12, {"l1": "a" * 32})
    started = control.public_run_started("0" * 12)
    assert started == "2030-01-01T00:00:00+00:00"
    assert control.booking_page("a" * 32, started_since="2029-12-01T00:00:00+00:00") == (
        "1" * 12, "0" * 12, "l1", started, hashlib.sha256(share.encode()).hexdigest())
    assert control.booking_page("a" * 32, started_since=started) is not None, "the horizon itself is inside"
    assert control.booking_page("a" * 32, started_since="2030-01-01T00:00:01+00:00") is None, "past the horizon"
    for wrong in ("b" * 32, "A" * 32, "a" * 31, "not-a-token"):
        assert control.booking_page(wrong, started_since="2029-12-01T00:00:00+00:00") is None


def test_a_control_file_with_k1s_booking_table_loses_the_pages_own_end_and_keeps_its_pages(tmp_path):
    """K1 wrote a page's end into ``booking_tokens.expires_at`` (NOT NULL): a file written then must still open and
    take new pages — the column is dropped, and every page it held still opens while its scout lives."""
    path = tmp_path / "control.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE booking_tokens (token_hash TEXT PRIMARY KEY, ws_id TEXT NOT NULL, "
                   "run_id TEXT NOT NULL, lead_id TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL)")
        db.execute("INSERT INTO booking_tokens VALUES(?,?,?,?,?,?)", (hashlib.sha256(b"a" * 32).hexdigest(), "1" * 12,
                                                                      "0" * 12, "l1", "2030-01-01T00:00:00+00:00",
                                                                      "2030-01-02T00:00:00+00:00"))
    db.close()
    clock = Clock(datetime(2030, 1, 1, tzinfo=timezone.utc))
    control = ControlPlane(path, "x" * 40, clock=clock)
    control.add_public_run("0" * 12, "1" * 12)
    control.add_booking_tokens("0" * 12, "1" * 12, {"l2": "b" * 32})
    names = {row["name"] for row in control._all("PRAGMA table_info(booking_tokens)")}
    assert names == {"token_hash", "ws_id", "run_id", "lead_id", "created_at"}
    clock.advance(days=5)                   # past the end K1 wrote for the first page
    for token, lead_id in (("a" * 32, "l1"), ("b" * 32, "l2")):
        found = control.booking_page(token, started_since="2029-12-01T00:00:00+00:00")
        assert found is not None and found[2] == lead_id


def test_a_verified_page_stays_verified_whatever_a_later_answer_says(tmp_path):
    store = Store(tmp_path / "phiuto.sqlite3")
    store.set_booking("r" * 12, "calendly", LINK, [("l1", "AbCdEfGh_-123456", "f" * 64),
                                                   ("l2", "BbCdEfGh_-123456", "e" * 64)])
    store.report_booking("r" * 12, "l1", "f" * 64, "invitee")
    assert store.booking_verdicts("r" * 12, {"AbCdEfGh_-123456": True, "BbCdEfGh_-123456": True}) == 1, \
        "a page nobody reported is never verified"
    assert store.booking_verdicts("r" * 12, {"AbCdEfGh_-123456": False}) == 0
    assert [p["status"] for p in store.booking_pages("r" * 12)] == ["verified", "issued"]


def test_the_retention_sweep_of_a_workspace_takes_a_swept_runs_booking_rows(tmp_path):
    store = Store(tmp_path / "phiuto.sqlite3")
    store.create_run("a" * 12, "https://nordlys.example/", {})
    store.update_run("a" * 12, status="done")
    store.set_booking("a" * 12, "calendly", LINK, [("l1", "AbCdEfGh_-123456", "f" * 64)])
    store._run("UPDATE runs SET created_at='2000-01-01T00:00:00+00:00'")
    swept = store.sweep(payload_days=2, result_days=180)
    assert swept["bookings"] == 1
    assert store.booking_pages("a" * 12) == [] and store.booking_link("a" * 12) is None


# ── 6. verification with a Calendly token: used once, kept nowhere ──────────


def invitee_answer(ref: str) -> dict[str, Any]:
    return {"resource": {"name": "Anna Svensson", "email": "anna.svensson@acme.example", "status": "active",
                         "tracking": {"utm_source": "phiuto", "utm_content": ref}}}


def calendly(answers: Mapping[str, httpx.Response] | None = None, default: int | None = None):
    """A MockTransport standing in for api.calendly.com: ``answers`` by invitee uuid; unlisted ones answer ``default``,
    or match the ref kept for that invitee in ``refs``."""
    seen: list[httpx.Request] = []
    refs: dict[str, str] = {}

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.url.host == "api.calendly.com", request.url
        invitee = request.url.path.rsplit("/", 1)[-1]
        if answers and invitee in answers:
            return answers[invitee]
        if default is not None:
            return httpx.Response(default, headers={"Location": "https://evil.example/"})
        return httpx.Response(200, json=invitee_answer(refs.get(invitee, "")))

    return httpx.MockTransport(handle), seen, refs


def reported(client: TestClient, s: dict[str, str], n: int | None = None) -> list[tuple[str, str]]:
    """Every page of the scout reported with its own invitee; ``(invitee uuid, ref)`` per page."""
    out = []
    for i, token in enumerate(list(page_tokens(owner_links(client, s)).values())[:n]):
        ids = report_ids(i)
        assert report(client, token, ids, visitor=f"198.51.100.{i + 1}").status_code == 200
        ref = next(r["ref"] for r in workspace_rows(client, s) if ids["invitee_uri"] in json.loads(r["invitees"]))
        out.append((ids["invitee_uri"].rsplit("/", 1)[-1], ref))
    return out


def test_a_reported_booking_is_verified_when_calendly_carries_its_ref_and_counts_are_all_that_come_back(scout,
                                                                                                        caplog):
    caplog.set_level(logging.DEBUG)
    transport, seen, refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    (match_invitee, match_ref), (other_invitee, _other_ref), _third = reported(client, s)
    refs[match_invitee] = match_ref
    refs[other_invitee] = "NotThisPagesRef1"
    token = calendly_token()
    answer = verify(client, s, token)
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"checked": 3, "verified": 1, "not_confirmed": 2, "left": 0}
    statuses = [(item["status"], item["label"]) for item in links(client, s)["links"]]
    assert statuses == [("verified", booking.STATUS_LABELS["verified"]),
                        ("verify_failed", booking.STATUS_LABELS["verify_failed"]),
                        ("verify_failed", booking.STATUS_LABELS["verify_failed"])]
    assert [r.headers["authorization"] for r in seen] == [f"Bearer {token}"] * 3
    assert workspace_rows(client, s)[0]["updated_at"]
    # never kept, never said: not in the log, not in any database file, not in the answer
    assert token not in caplog.text and token.split(".")[2] not in caplog.text
    assert "Anna Svensson" not in caplog.text and "anna.svensson@" not in answer.text
    client.app.state.workspaces.close_all()
    for path in client.app.state.settings.data_dir.rglob("*"):
        if path.is_file():
            blob = path.read_bytes()
            assert token.encode() not in blob and token.split(".")[2].encode() not in blob, path
            assert b"anna.svensson@" not in blob, path
    # a verified page stays verified; a page Calendly did not confirm may be checked again
    refs[other_invitee] = next(r["ref"] for r in workspace_rows(client, s) if r["invitees"].endswith(
        f'{other_invitee}"]'))
    again = verify(client, s, token, visitor="203.0.113.44")
    assert again.json() == {"checked": 2, "verified": 1, "not_confirmed": 1, "left": 0}
    assert len(seen) == 5


def test_a_booking_the_prospect_cancelled_since_is_not_confirmed(scout):
    """K1 review M-5 (research record §B.4): Calendly keeps the ref on a cancelled invitee too — only an active one is
    "Confirmed with Calendly: a booking carrying this page's reference."; a cancelled one reads as not confirmed."""
    answers: dict[str, httpx.Response] = {}
    transport, seen, _refs = calendly(answers)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    ((invitee, ref),) = reported(client, s, 1)
    cancelled = invitee_answer(ref)
    cancelled["resource"]["status"] = "canceled"
    answers[invitee] = httpx.Response(200, json=cancelled)
    assert verify(client, s).json() == {"checked": 1, "verified": 0, "not_confirmed": 1, "left": 0}
    listed = links(client, s)["links"][0]
    assert (listed["status"], listed["label"]) == ("verify_failed", booking.STATUS_LABELS["verify_failed"])
    assert len(seen) == 1


def test_a_redirect_is_never_followed_and_decides_nothing(scout):
    transport, seen, _refs = calendly(default=302)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    reported(client, s, 1)
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (503, {"detail": publicview.PUBLIC_VOCAB["calendly_unavailable"],
                                                         "code": "calendly_unavailable"})
    assert [r.url.host for r in seen] == ["api.calendly.com"], "one request; the redirect's target never asked"
    assert workspace_rows(client, s)[0]["status"] == "reported_unverified"


def test_a_token_calendly_refuses_changes_nothing_and_says_so(scout):
    transport, seen, _refs = calendly(default=401)
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    reported(client, s)
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (400, {"detail": publicview.PUBLIC_VOCAB["calendly_token_refused"],
                                                         "code": "calendly_token_refused"})
    assert len(seen) == 1 and {r["status"] for r in workspace_rows(client, s)} == {"reported_unverified"}


def test_verification_checks_at_most_twenty_reported_pages_a_call(scout):
    transport, seen, _refs = calendly()
    client = serve(scout, n=25, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    plane = client.app.state.public
    for i, token in enumerate(page_tokens(owner_links(client, s)).values()):
        ids = booking.validate_report("calendly", report_ids(i))
        assert client.portal.call(plane.report_booking, token, ids["invitee"]) is not None
    answer = verify(client, s)
    assert answer.json() == {"checked": 20, "verified": 0, "not_confirmed": 20, "left": 5}
    assert len(seen) == booking.MAX_VERIFY == 20


def test_only_reported_calendly_bookings_are_checked(scout):
    transport, seen, _refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    assert verify(client, s).json() == {"checked": 0, "verified": 0, "not_confirmed": 0, "left": 0}
    put_link(client, s, "https://meetings.hubspot.com/anna")
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (409, {"detail": publicview.PUBLIC_VOCAB["booking_verify_provider"],
                                                         "code": "booking_verify_provider"})
    assert seen == []


@pytest.mark.parametrize("value", ["x" * 10, "has space in it here", 42, None, "é" * 30])
def test_a_calendly_token_of_the_wrong_shape_is_refused_before_anything(scout, value):
    transport, seen, _refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    answer = client.post(f"/api/public/runs/{s['id']}/booking/verify", json={"calendly_token": value},
                         headers=owner(s))
    assert (answer.status_code, answer.json()) == (400, {"detail": publicview.PUBLIC_VOCAB["calendly_token_invalid"],
                                                         "code": "calendly_token_invalid"})
    assert seen == []


def test_verification_is_off_when_the_operator_says_so(scout):
    transport, seen, _refs = calendly()
    client = serve(scout, booking_transport=transport)
    client.app.state.hosting = public_config(booking_verify="")
    s = new_scout(client)
    put_link(client, s)
    answer = verify(client, s)
    assert (answer.status_code, answer.json()) == (404, {"detail": publicview.PUBLIC_VOCAB["booking_verify_off"],
                                                         "code": "booking_verify_off"})
    assert seen == []


def test_verification_that_is_off_says_so_before_the_body_or_any_token_is_read(scout):
    """The switch is a dependency of the route (architecture plan §5 rule 3: no handler tests ``hosting``; K1 review
    M-2), so it answers before the handler reads a body or a token: a malformed body and a stranger alike."""
    client = serve(scout, hosting=public_config(booking_verify=""))
    s = new_scout(client)
    for request in ({"content": b"{not json"}, {"json": {"calendly_token": 42}}):
        answer = client.post(f"/api/public/runs/{s['id']}/booking/verify", headers=owner(s), **request)
        assert (answer.status_code, answer.json()["code"]) == (404, "booking_verify_off")
    stranger = client.post("/api/public/runs/" + "c" * 32 + "/booking/verify",
                           json={"calendly_token": calendly_token()}, headers=CSRF)
    assert (stranger.status_code, stranger.json()["code"]) == (404, "booking_verify_off")


def test_verification_is_limited_per_address(scout):
    transport, _seen, _refs = calendly()
    client = serve(scout, booking_transport=transport)
    s = new_scout(client)
    put_link(client, s)
    limit, _ = auth.rate_limit("booking_verify.ip")
    for _ in range(limit):
        assert verify(client, s, visitor="203.0.113.70").status_code == 200
    assert verify(client, s, visitor="203.0.113.70").status_code == 429


def test_the_operator_switches_verification_with_one_variable():
    assert load_hosting(ENV).booking_verify == "calendly_token", "on by default in public mode: it stores nothing"
    assert load_hosting({**ENV, "PHIUTO_BOOKING_VERIFY": "off"}).booking_verify == ""
    assert load_hosting({**ENV, "PHIUTO_BOOKING_VERIFY": " Calendly_Token "}).booking_verify == "calendly_token"
    with pytest.raises(HostingConfigError, match="PHIUTO_BOOKING_VERIFY"):
        load_hosting({**ENV, "PHIUTO_BOOKING_VERIFY": "oauth"})


# ── 7. exports ───────────────────────────────────────────────────────────────


def test_the_exports_carry_each_leads_booking_status_and_label_and_never_a_pages_address(scout):
    """K1g M1 (audit BK-M1: L1-03): an export is the SHARE link's — a file anyone holding the link downloads — and it
    printed every page's full address, so it handed each page to whoever the link was forwarded to. Each lead's status
    and label stay; no page address, no page token. Mutant: ``booking_export`` writing the page's address again."""
    client = serve(scout)
    s = new_scout(client)
    plain = client.get(f"/api/public/runs/{s['id']}/export/csv").text
    assert "booking_status" not in plain.splitlines()[0]
    assert "booking" not in client.get(f"/api/public/runs/{s['id']}/export/json").json()
    tokens = page_tokens(put_link(client, s).json())
    report(client, next(iter(tokens.values())))

    rows = list(csv.reader(io.StringIO(client.get(f"/api/public/runs/{s['id']}/export/csv").text.lstrip("﻿"))))
    header = rows[0]
    assert header[-2:] == ["booking_status", "booking_label"] and "booking_page" not in header
    assert header[:-2] == list(csv.reader(io.StringIO(plain.lstrip("﻿"))))[0], "no column moved"
    run = client.get(f"/api/public/runs/{s['id']}").json()
    assert [row[-2:] for row in rows[1:]] == [["reported_unverified", booking.REPORTED],
                                              ["issued", booking.STATUS_LABELS["issued"]],
                                              ["issued", booking.STATUS_LABELS["issued"]]]
    exported = client.get(f"/api/public/runs/{s['id']}/export/json").json()
    assert exported["booking"] == {"provider": "calendly", "url": LINK, "pages": [
        {"lead_id": lead["id"], "status": status, "label": booking.STATUS_LABELS[status]}
        for lead, status in zip(run["result"]["leads"], ("reported_unverified", "issued", "issued"))]}
    page = client.get(f"/api/public/runs/{s['id']}/export/html").text
    assert "Reported by the prospect&#x27;s browser — not verified." in page and "Acme Stål AB" in page
    for fmt in ("json", "csv", "html"):
        text = client.get(f"/api/public/runs/{s['id']}/export/{fmt}").text
        assert BOOK_PATH not in text and not [token for token in tokens.values() if token in text], fmt


# ── 8. the vocabulary, the seam, CORS ────────────────────────────────────────


def test_a_stored_link_the_provider_table_would_not_rebuild_is_no_link():
    """The one URL a public answer does not put through the name net is the seller's own link — so it leaves only as
    ``booking.parse_booking_link`` rebuilds it, for its own provider."""
    page = booking.page_token("0123456789abcdef" * 2, "AbCdEfGh_-123456")
    opened = OpenedPage(scout=ScoutRef("w", "r"), provider="calendly", url="https://calendly.com.evil.tld/anna/30min",
                        expires_at="2030-01-31T00:00:00+00:00",
                        page=BookingPage(lead_id="l1", ref="AbCdEfGh_-123456", status="opened"), scout_key="k")
    view = {"model": {}, "result": {"leads": []}}
    for provider, url in (("calendly", "https://calendly.com.evil.tld/anna/30min"),
                          ("hubspot", LINK), ("calendly", LINK + "?hide_gdpr_banner=1")):
        kept = Booking(provider=provider, url=url, pages=(opened.page,))
        assert publicview.public_booking(kept, delete_token="0123456789abcdef" * 2) == no_link()
        assert publicview.public_booking(kept) == no_link()
        answer = publicview.public_book(view, OpenedPage(scout=opened.scout, provider=provider, url=url,
                                                         expires_at=opened.expires_at, page=opened.page,
                                                         scout_key="k"),
                                        embed_domain="localhost:3000")
        assert (answer["provider"], answer["url"]) == ("", "") and "embed_url" not in answer, url
        assert "evil" not in json.dumps(answer) and page not in json.dumps(answer)


def test_the_book_answer_nets_the_scouts_words_again():
    """``public_book`` reads a projection — already netted — and nets what it picks once more: the second net holds on
    its own (here over a hand-built view the projection never saw)."""
    view = {"model": {"seller_name": "Nordlys", "offer": {"value": "Ring 070-123 45 67 eller skriv till anna@acme.example"}},
            "result": {"leads": [{"id": "l1", "company": {"name": "Acme AB"}, "signals": [
                {"type": "funding", "summary": "Raised €4 000 000", "strength": 0.9, "verified": True,
                 "date": "2026-09-01", "evidence": [{"url": "https://www.linkedin.com/in/anna-svensson-1a2b"}]}]}]}}
    opened = OpenedPage(scout=ScoutRef("w", "r"), provider="calendly", url=LINK, expires_at="2030-01-31T00:00:00+00:00",
                        page=BookingPage(lead_id="l1", ref="AbCdEfGh_-123456", status="opened"), scout_key="k")
    answer = publicview.public_book(view, opened, embed_domain="localhost:3000")
    assert answer["expires_on"] == "2030-01-31" and "expires_at" not in answer
    assert answer["seller"] == {"name": "Nordlys", "offer": ""}
    assert answer["prospect"]["why_now"] == "" and "anna-svensson" not in answer["prospect"]["source_url"]
    assert answer["prospect"]["company"] == "Acme AB" and answer["prospect"]["source_date"] == "2026-09-01"


def test_the_public_vocabulary_names_every_booking_status_and_refusal():
    for code, sentence in {**booking.STATUS_LABELS, **booking.REFUSALS}.items():
        assert publicview.PUBLIC_VOCAB[code] == sentence
        assert not publicview.STRICT.search(sentence) and not publicview.EURO.search(sentence), sentence


def _calls(source: str, name: str) -> list[ast.Call]:
    return [node for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name]


def test_every_refusal_of_the_booking_routes_is_a_sentence_of_the_public_vocabulary():
    """K1f item 6. ``api/booking.py`` builds every refusal of its own in ``_refused``, from ``booking.REFUSALS`` — a
    code missing there is a KeyError, never a sentence of its own — and what the booking routes take from elsewhere
    refuses from that table too: ``json_object`` (the booking bodies) and ``deps.bookings_checked`` (the verification
    switch). The vocabulary holds the table whole (above), so every code the booking routes refuse with has its one
    sentence in it. The refusals every public route shares (not_found, scout_busy, rate_limited, not_public) are deps'
    and Guards' own, not the booking routes'."""
    source = inspect.getsource(booking_routes)
    (problem,) = _calls(source, "Problem")
    refused = next(node for node in ast.walk(ast.parse(source))
                   if isinstance(node, ast.FunctionDef) and node.name == "_refused")
    assert ast.unparse(problem) in ast.unparse(refused) and "booking.REFUSALS[code]" in ast.unparse(problem)
    made = [*_calls(inspect.getsource(bodies.json_object), "Problem"),
            *_calls(inspect.getsource(deps.bookings_checked), "Problem")]
    said = {ast.unparse(call.args[1]) for call in made}
    assert said == {"booking.REFUSALS['body_too_large']", "booking.REFUSALS['bad_body']",
                    "booking.REFUSALS['booking_verify_off']"}
    assert set(booking.REFUSALS) <= set(publicview.PUBLIC_VOCAB)


def test_a_body_too_large_is_one_sentence_whoever_refuses_it(scout):
    """K1 review M-4: Guards and ``json_object`` answered the code ``body_too_large`` with two sentences, and neither
    was in the vocabulary the site's contract test reads. One sentence now, Guards' own words, in PUBLIC_VOCAB —
    pinned by what each refusal SAYS, so it holds wherever Guards lives after the server split (WP23)."""
    client = serve(scout)
    s = new_scout(client)
    said = {"detail": publicview.PUBLIC_VOCAB["body_too_large"], "code": "body_too_large"}
    guards = client.post("/api/public/runs", content=b" " * (1024 * 1024 + 1),
                         headers={**CSRF, "Content-Type": "application/json"})
    assert (guards.status_code, guards.json()) == (413, said)
    for method, path, cap in (("PUT", f"/api/public/runs/{s['id']}/booking", 2048),
                              ("POST", f"/api/public/runs/{s['id']}/booking/verify", 4096),
                              ("POST", "/api/public/book/" + "a" * 32 + "/report", 2048)):
        answer = client.request(method, path, content=b" " * (cap + 1), headers=owner(s))
        assert (answer.status_code, answer.json()) == (413, said), path


def test_the_booking_routes_are_the_share_tokens_family_and_none_is_under_scouts(scout):
    """K1f item 1 (ruled): every route a share token opens is ``/api/public/runs/{token}…``, the owner's booking routes
    too; a booking page keeps its own ``/api/public/book/{btoken}``. No route under ``/scouts/``."""
    client = serve(scout)
    paths = {route.path for route in client.app.routes if isinstance(route, APIRoute)}
    assert {path for path in paths if "book" in path} == {
        "/api/public/runs/{token}/booking", "/api/public/runs/{token}/booking/verify", "/api/public/book/{btoken}",
        "/api/public/book/{btoken}/report"}
    assert not [path for path in paths if "scouts" in path]


def test_the_site_may_send_a_put_from_its_own_origin(scout):
    client = serve(scout)
    preflight = client.options("/api/public/runs/" + "a" * 32 + "/booking",
                               headers={"Origin": SITE_ORIGIN, "Access-Control-Request-Method": "PUT",
                                        "Access-Control-Request-Headers": "content-type,x-phiuto-delete,"
                                                                          "x-phiuto-request"})
    assert preflight.status_code == 200 and "PUT" in preflight.headers["access-control-allow-methods"]
    assert preflight.headers["access-control-allow-origin"] == SITE_ORIGIN


def test_every_booking_route_stands_on_the_plane_and_on_nothing_else(scout):
    from tests.test_publicview import hosted_row

    row = hosted_row(status="done", error=None)
    plane = FakePlane(row, [])
    transport, seen, refs = calendly()
    client = scout(public=plane, booking_transport=transport)
    state = client.app.state
    real = state.runs, state.workspaces, state.control
    state.runs, state.workspaces, state.control = Forbidden("runs"), Forbidden("workspaces"), Forbidden("control")
    try:
        token, headers = FakePlane.TOKEN, {**CSRF, "X-Phiuto-Delete": FakePlane.DELETE}
        put = client.put(f"/api/public/runs/{token}/booking", json={"url": LINK}, headers=headers)
        assert put.status_code == 200 and [item["lead_id"] for item in put.json()["links"]] == ["l1"]
        assert client.get(f"/api/public/runs/{token}/booking", headers=headers).json() == put.json()
        assert "page_url_path" not in json.dumps(client.get(f"/api/public/runs/{token}/booking").json())
        page = page_tokens(put.json())["l1"]
        assert page == booking.page_token(FakePlane.DELETE, next(iter(plane.pages.values()))["ref"])
        opened = client.get(f"/api/public/book/{page}").json()
        assert opened["status"] == "opened" and opened["prospect"]["company"] == "Acme Stål AB"
        assert "Anna Svensson" not in json.dumps(opened, ensure_ascii=False)
        assert report(client, page).json()["status"] == "reported_unverified"
        refs[INVITEE[:-4] + "0000"] = next(iter(plane.pages.values()))["ref"]
        checked = client.post(f"/api/public/runs/{token}/booking/verify",
                              json={"calendly_token": calendly_token()}, headers=headers)
        assert checked.json() == {"checked": 1, "verified": 1, "not_confirmed": 0, "left": 0} and len(seen) == 1
        csv_text = client.get(f"/api/public/runs/{token}/export/csv").text
        assert "booking_status" in csv_text and page not in csv_text
        assert client.delete(f"/api/public/runs/{token}/booking", headers=headers).status_code == 204
        assert client.get(f"/api/public/book/{page}").content == NOT_FOUND
    finally:
        state.runs, state.workspaces, state.control = real


def test_the_plane_answers_a_gone_scouts_booking_as_gone(scout):
    client = serve(scout)
    s = new_scout(client)
    put_link(client, s)
    ws_id, run_id = client.app.state.runs.public_lookup(s["id"])
    client.app.state.workspaces.retire(ws_id)
    with pytest.raises(ScoutGone):
        client.portal.call(client.app.state.public.booking, ScoutRef(ws_id, run_id))
    assert client.get(f"/api/public/runs/{s['id']}/booking").content == NOT_FOUND

