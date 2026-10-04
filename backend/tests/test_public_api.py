"""The public scout's HTTP surface (B2; ledger Rulings 16-17, 21-22, 30-32, 42, 45, 47, 58, 62; architecture plan §5):
``/api/public/*`` on the share token, the one minimiser in front of every answer, CORS for exactly the site's origin
and the second CSRF origin, and the seam (``PublicPlane``) the routes stand on.

Offline fixture web, OfflineLLM, no network, no key; every address is from the documentation ranges."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import math
import re
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Mapping, Sequence

import pytest
from starlette.testclient import TestClient

from phiuto import auth, booking, publicplane, publicview, server
from phiuto.api import session as api_session
from phiuto.api import streams
from phiuto.auth import RateLimiter
from phiuto.config import Settings
from phiuto.hosting import Hosting
from phiuto.llm import LLMUnavailable
from phiuto.models import RunOptions
from phiuto.booking import BookingLink
from phiuto.publicplane import Booking, BookingPage, OpenedPage, PublicScout, ScoutGone, ScoutRef, StoredRun
from phiuto.server import create_app
from phiuto.tenancy import clamp_options
from tests.conftest import BASE_URL, CSRF, SITE, FakeClock, hosted_config
from tests.test_people_off import _GIVEN, _SLUGS, _SURNAMES, named_web  # noqa: F401 — named_web is a fixture
from tests.test_public_mode import held, public_config

VISITOR, NEIGHBOUR = "203.0.113.9", "198.51.100.7"
SITE_ORIGIN = "http://localhost:3000"
FROM_SITE = {**CSRF, "Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"}
NOT_FOUND = b'{"detail":"There is no such scout.","code":"not_found"}'
NOT_PUBLIC = {"detail": "This service does not serve public scouts.", "code": "not_public"}
TOKEN_SHAPE = re.compile(r"[a-f0-9]{32}")
WEB = Path(__file__).parent / "fixtures" / "web"
# the people the fixture web's team pages, about pages and press NAME (collected from its HTML below)
NAMED = ("Karin Lindqvist-Testperson", "Olle Provsson", "Maja Exempelsson", "Elsa Låtsasdotter", "Sven Fiktivsson",
         "Rut Modellsson", "Tove Syntetsson", "Bo Hittepåsson", "Gunnar Påhittsson")
PERSONAL_ADDRESSES = ("karin.lindqvist@", "elsa@", "gunnar@")
# In no answer at all. "budget" is not here: a model may write that a prospect "may not yet own the budget" (HARD
# keeps it, Ruling 20 REFINED); what the SERVICE writes is held to STRICT, and the golden test checks that part apart.
MONEY_OR_PROVIDER = ("€", "EUR", "OpenAI", "API key", "proj_TEST123")
# what the fixture Hacker News API (tests/fixtures/api/hn_algolia.json) sends and no answer may carry (C3, Ruling 46
# (2)): a story's submitter, its own text, a comment's text, and the address a story links to
HN_UNREAD = ("canary_hn_submitter", "CANARY STORY TEXT", "CANARY COMMENT", "canary-link.example")


def settings_for(tmp_path: Path, **over: Any) -> Settings:
    return Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, default_n_leads=4, **over)


@pytest.fixture
def scout(tmp_path):
    """``scout(hosting=None, settings_=None, **state) -> TestClient`` for a public server (or any other ``hosting``),
    the lifespan running. ``state`` is set on ``app.state`` before it starts. Requests come from VISITOR; a test that
    needs a second visitor names it in the ``X-Test-Client`` header (``client_ip_header``)."""
    stack = ExitStack()

    def go(hosting: Hosting | None = None, settings_: Settings | None = None, **state: Any) -> TestClient:
        app = create_app(settings_ or settings_for(tmp_path), hosting or public_config())
        app.state.client_ip_header, app.state.allow_lan = "X-Test-Client", False
        for name, value in state.items():
            setattr(app.state, name, value)
        return stack.enter_context(TestClient(app, base_url=BASE_URL, client=(VISITOR, 5555)))

    yield go
    stack.close()


def start(client: TestClient, website: str = SITE, *, visitor: str = VISITOR, headers: dict | None = None,
          **body: Any):
    return client.post("/api/public/runs", json={"website": website, **body},
                       headers={**CSRF, "X-Test-Client": visitor, **(headers or {})})


def started(client: TestClient, **kwargs: Any) -> dict[str, str]:
    answer = start(client, **kwargs)
    assert answer.status_code == 201, answer.text
    return answer.json()


def finish(client: TestClient, token: str) -> str:
    """Wait for the scout's run to end, through the supervisor; returns the engine's internal run id."""
    found = client.app.state.runs.public_lookup(token)
    assert found is not None
    client.portal.call(client.app.state.runs.wait, found[1])
    return found[1]


def events_text(client: TestClient, token: str, **headers: str) -> str:
    with client.stream("GET", f"/api/public/runs/{token}/events", headers=headers) as answer:
        assert answer.status_code == 200, answer.read()
        return answer.read().decode("utf-8")


def frames(text: str) -> list[dict]:
    return [json.loads(line.removeprefix("data: ")) for line in text.splitlines()
            if line.startswith("data: ") and not line.startswith('data: {"status"')]


def strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (k, *strings(v))]
    if isinstance(value, list):
        return [s for item in value for s in strings(item)]
    return []


def keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys(v)}
    if isinstance(value, list):
        return {k for item in value for k in keys(item)}
    return set()


def dicts(value: Any) -> list[dict]:
    if isinstance(value, dict):
        return [value, *(d for v in value.values() for d in dicts(v))]
    if isinstance(value, list):
        return [d for item in value for d in dicts(item)]
    return []


def tokens_left(client: TestClient, scope: str, key: str) -> float:
    """What a rate-limit bucket holds (the limiter's own table; a test may look)."""
    table = client.app.state.limiter._scopes.get(scope, {})
    bucket = table.get(auth._bucket_key(scope, key))
    limit, _per = auth.rate_limit(scope, client.app.state.hosting)
    return float(limit) if bucket is None else bucket[0]


# ── 1. the happy path ────────────────────────────────────────────────────────


def test_a_visitor_starts_a_scout_reads_it_live_and_downloads_it(scout):
    client = scout()
    answer = start(client, headers={"Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"})
    assert answer.status_code == 201, answer.text
    body = answer.json()
    assert set(body) == {"id", "delete_token"} and body["id"] != body["delete_token"]
    assert TOKEN_SHAPE.fullmatch(body["id"]) and TOKEN_SHAPE.fullmatch(body["delete_token"])
    assert answer.headers["cache-control"] == "no-store"
    assert answer.headers["access-control-allow-origin"] == SITE_ORIGIN
    token = body["id"]
    run_id = finish(client, token)

    run = client.get(f"/api/public/runs/{token}")
    assert run.status_code == 200 and run.json()["status"] == "done" and run.json()["id"] == token
    assert run_id not in run.text, "the engine's own id stays internal"

    stream = events_text(client, token)
    assert stream.startswith("retry: 1000\n\n") and stream.endswith('event: end\ndata: {"status": "done"}\n\n')
    seqs = [event["seq"] for event in frames(stream)]
    assert seqs == sorted(seqs) and seqs, "every event, in order, then the end"
    later = events_text(client, token, **{"Last-Event-ID": str(seqs[-2])})
    assert [event["seq"] for event in frames(later)] == seqs[-1:], "a reconnect resumes after the id it saw"

    day = run.json()["created_at"][:10]
    for fmt, media in (("json", "application/json"), ("csv", "text/csv"), ("html", "text/html")):
        exported = client.get(f"/api/public/runs/{token}/export/{fmt}")
        assert exported.status_code == 200 and exported.headers["content-type"].startswith(media), fmt
        # the day it ran, never a piece of the link (B2 review access-5)
        assert exported.headers["content-disposition"] == f'attachment; filename="scout-{day}.{fmt}"'
        assert run_id not in exported.text
    page = client.get(f"/api/public/runs/{token}/export/html")
    assert page.headers["content-security-policy"] == "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    assert page.headers["x-content-type-options"] == "nosniff"
    unknown_format = client.get(f"/api/public/runs/{token}/export/pdf")
    assert (unknown_format.status_code, unknown_format.content) == (404, NOT_FOUND), "one 404, even to the holder"

    # the demo UI is the hosted product's; a public server serves none of it (Ruling 51: load-bearing)
    assert client.get("/").status_code == 404 and client.get("/ui/app.js").status_code == 404


def test_the_stream_of_an_ended_scout_ends_with_these_exact_bytes(scout):
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    tail = events_text(client, token).rsplit("\n\n", 2)[-2] + "\n\n"
    assert tail == 'event: end\ndata: {"status": "done"}\n\n'
    assert streams.end_frame("gone") == 'event: end\ndata: {"status": "gone"}\n\n'


# ── 2. the golden leak test ──────────────────────────────────────────────────


def fixture_names() -> list[str]:
    """The names the fixture web prints, checked against its HTML so this list cannot drift from it."""
    html = "\n".join(p.read_text(encoding="utf-8") for p in WEB.rglob("*") if p.is_file())
    for name in NAMED:
        assert name in html, f"{name} is not in the fixture web any more"
    return list(NAMED)


def surname(name: str) -> str:
    return name.split(" ", 1)[1]


def ascii_fold(text: str) -> str:
    return text.casefold().translate(str.maketrans("åäöé", "aaoe"))


def test_the_golden_public_scout_names_nobody_and_prices_nothing_in_any_answer(scout, named_web):
    """A full offline public scout over a fixture web whose team pages, about pages and press NAME people — P1's
    "Grundare Anna Svensson" and "Erik Berg utsedd till ny CFO" among them. Every answer a visitor can get is read:
    the run, every event frame, the three exports, health and session."""
    client = scout()
    token = started(client, headers={"Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"})["id"]
    run_id = finish(client, token)
    run = client.get(f"/api/public/runs/{token}")
    view = run.json()
    assert view["status"] == "done" and view["result"]["people"] is False and view["result"]["leads"]
    assert view["strategy"] and view["strategy"]["segments"], "the playbook runs in a public scout (Ruling 59)"
    answers = {"run": run.text, "events": events_text(client, token),
               "health": client.get("/api/health").text, "session": client.get("/api/session").text,
               **{fmt: client.get(f"/api/public/runs/{token}/export/{fmt}").text for fmt in ("json", "csv", "html")}}

    names = fixture_names()
    for where, text in answers.items():
        folded = ascii_fold(text)
        assert not [n for n in names if ascii_fold(surname(n)) in folded], (where, [n for n in names
                                                                                   if ascii_fold(surname(n)) in folded])
        assert not [a for a in PERSONAL_ADDRESSES if a in text], where
        assert not _SURNAMES.search(text) and not _GIVEN.search(text), (where, _SURNAMES.search(text),
                                                                         _GIVEN.search(text))
        assert not [slug for slug in _SLUGS if slug in folded], where
        assert not [word for word in MONEY_OR_PROVIDER if word in text], (where, [w for w in MONEY_OR_PROVIDER
                                                                                  if w in text])
        assert not [word for word in HN_UNREAD if word in text], where
        assert run_id not in text, where
    # what the service itself wrote says no money word, no budget, no provider (STRICT) — the plan, the goal's
    # statement, the gap report, the playbook's flags, the gaps the seller's model flagged, each lead's confidence
    # and routing lines, and every ticker message
    result = view["result"]
    engine_text = [*strings(view["plan"]), view["goal"]["statement"], *view["goal"]["assumptions"],
                   *view["strategy"]["flags"], *view["model"]["gaps_flagged"],
                   *strings(result["gap_report"]), *(m for f in frames(answers["events"]) for m in [f["message"]]),
                   *(s for lead in result["leads"] for s in (*strings(lead["confidence"]), *strings(lead["routing"]),
                                                             *lead["raise_confidence"]))]
    assert not [s for s in engine_text if s != "budget_ceiling" and publicview.STRICT.search(s)]
    bodies = [view, json.loads(answers["json"]), *frames(answers["events"])]
    for body in bodies:
        assert not keys(body) & {"person", "buying_group", "profile_url", "opener", "personal_data", "extras",
                                 "outcomes", "review_token", "person_identification"}
        assert not [k for k in keys(body) if ("cost" in k or "eur" in k) and k != "cost_of_default"]
        assert not [d for d in dicts(body) if d.get("scope") == "personal_work"]
    header = answers["csv"].lstrip("﻿").splitlines()[0].split(",")
    assert not {"person", "title", "person_id", "opener", "profile_link_seen_in_search"} & set(header)
    assert "Estimated model cost" not in answers["html"] and "Seller model (JSON)" not in answers["html"]
    # B5: the studies leave exactly as stored — a Reddit study from the search fallback (the offline ladder has no free
    # tier) and the LinkedIn company pages: their shapes carry no money and no person (Ruling 9)
    ws_id, internal = client.app.state.runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        stored = store.get_run(internal)["result"]["studies"]
    assert stored["reddit"]["source"] == "search" and stored["reddit"]["top"] and stored["linkedin"]["top"]
    assert result["studies"] == stored
    # C3: the Hacker News study from the fixture API, its titles link text to each story's discussion page and nothing
    # else — the fixture's title and theme that name a person never reach a visitor (the name checks above)
    hackernews = result["studies"]["hackernews"]
    assert hackernews["source"] == "api" and hackernews["top"] and hackernews["themes"]
    assert all(p["url"].startswith("https://news.ycombinator.com/item?id=") and p["subreddit"] == p["snippet"] == ""
               for p in hackernews["top"])


# ── 4. one 404 for every way a token opens nothing ───────────────────────────


def test_every_token_that_opens_nothing_gets_the_same_bytes_and_costs_the_guesser(scout):
    client = scout(engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    scout_ = started(client)
    token, delete_token = scout_["id"], scout_["delete_token"]
    unknown = "f" * 32
    for path in (f"/api/public/runs/{token[:12]}", f"/api/public/runs/{unknown}", f"/api/public/runs/{token.upper()}",
                 f"/api/public/runs/{token}x", f"/api/public/runs/{unknown}/events",
                 f"/api/public/runs/{unknown}/export/csv", "/api/public/runs/%2e%2e",
                 f"/api/public/runs/{token}/export/pdf", f"/api/public/runs/{unknown}/export/pdf"):
        answer = client.get(path)
        assert (answer.status_code, answer.content) == (404, NOT_FOUND), path
    wrong = client.delete(f"/api/public/runs/{token}", headers={**CSRF, "X-Phiuto-Delete": unknown})
    missing = client.delete(f"/api/public/runs/{token}", headers=CSRF)
    swapped = client.delete(f"/api/public/runs/{delete_token}", headers={**CSRF, "X-Phiuto-Delete": token})
    assert [(a.status_code, a.content) for a in (wrong, missing, swapped)] == [(404, NOT_FOUND)] * 3
    assert client.get(f"/api/public/runs/{token}").status_code == 200, "a wrong delete token deleted nothing"
    # each of those twelve 404s was charged, once, to the guesser's own bucket (30 per ten minutes) — an unknown
    # export format on the scout's own token too (REVISION 3: every public 404)
    assert tokens_left(client, "public_miss.ip", VISITOR) == 18.0

    ws_id = client.app.state.runs.public_lookup(token)[0]
    gone = client.delete(f"/api/public/runs/{token}", headers={**CSRF, "X-Phiuto-Delete": delete_token})
    assert gone.status_code == 204 and gone.content == b""
    assert not (client.app.state.settings.data_dir / "ws" / ws_id).exists()
    assert client.app.state.control.public_run(token) is None
    again = client.delete(f"/api/public/runs/{token}", headers={**CSRF, "X-Phiuto-Delete": delete_token})
    for answer in (again, client.get(f"/api/public/runs/{token}"), client.get(f"/api/public/runs/{token}/export/json")):
        assert (answer.status_code, answer.content) == (404, NOT_FOUND)


def test_a_handle_whose_workspace_is_gone_answers_the_same_404(scout):
    """A control row can outlive its directory (a failed removal half-way, a restore): retired, purged or closed,
    it answers exactly as a token never issued."""
    client = scout(engine_factory=held())
    token = started(client)["id"]
    runs = client.app.state.runs
    ws_id, run_id = runs.public_lookup(token)
    client.portal.call(runs._stop_all, ws_id, 5.0)
    client.portal.call(runs._retire_public, ws_id)            # retired, not purged: its row still resolves
    for path in (f"/api/public/runs/{token}", f"/api/public/runs/{token}/events",
                 f"/api/public/runs/{token}/export/json"):
        answer = client.get(path)
        assert (answer.status_code, answer.content) == (404, NOT_FOUND), path


def test_too_many_misses_from_one_address_are_refused_with_a_wait(scout):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    for _ in range(30):
        assert client.get(f"/api/public/runs/{'e' * 32}").status_code == 404
    refused = client.get(f"/api/public/runs/{'e' * 32}")
    assert refused.status_code == 429 and refused.json()["code"] == "rate_limited"
    assert int(refused.headers["retry-after"]) == math.ceil(600 / 30)
    assert client.get(f"/api/public/runs/{'e' * 32}", headers={"X-Test-Client": NEIGHBOUR}).status_code == 404


# ── 5. rate limits, refunds and the refusals' waits ──────────────────────────


def test_a_refused_start_gives_the_visitor_back_the_starts_it_charged(scout):
    """Ruling 17 REVISED: a capacity or fairness refusal must not burn the visitor's hourly allowance. Two starts
    an hour (the deployment's own number); four refusals between them; both starts still happen."""
    client = scout(public_config(runs_per_ip_hour=2), engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    first = started(client)
    for _ in range(4):
        busy = start(client)
        assert (busy.status_code, busy.json()["code"], busy.headers["retry-after"]) == (429, "visitor_busy", "60")
        assert busy.json()["detail"] == publicview.PUBLIC_VOCAB["visitor_busy"], "the vocabulary's own sentence"
    assert tokens_left(client, "run_start.ip", VISITOR) == 1.0
    assert client.delete(f"/api/public/runs/{first['id']}",
                         headers={**CSRF, "X-Phiuto-Delete": first["delete_token"]}).status_code == 204
    second = started(client)
    assert client.delete(f"/api/public/runs/{second['id']}",
                         headers={**CSRF, "X-Phiuto-Delete": second["delete_token"]}).status_code == 204
    limited = start(client)
    assert (limited.status_code, limited.json()["code"]) == (429, "rate_limited")
    assert int(limited.headers["retry-after"]) == math.ceil(3600 / 2), "the time one start takes to come back"


def test_the_hour_and_the_day_are_charged_together_or_not_at_all(scout):
    client = scout(public_config(runs_per_ip_hour=5, runs_per_ip_day=1), engine_factory=held(),
                   limiter=RateLimiter(clock=FakeClock()))
    first = started(client)
    client.delete(f"/api/public/runs/{first['id']}", headers={**CSRF, "X-Phiuto-Delete": first["delete_token"]})
    refused = start(client)
    assert (refused.status_code, refused.json()["code"]) == (429, "rate_limited")
    assert tokens_left(client, "run_start.ip", VISITOR) == 4.0, "the hour's token is handed back when the day refuses"
    assert tokens_left(client, "run_start_daily.ip", VISITOR) == 0.0


def test_the_service_refusals_say_how_long_to_wait(scout):
    from datetime import datetime, timezone

    client = scout(public_config(max_runs_global=1, max_daily_spend_eur=40.0, max_visitor_share=1.0),
                   engine_factory=held(), limiter=RateLimiter(clock=FakeClock()),
                   clock=lambda: datetime(2030, 1, 1, 20, 0, tzinfo=timezone.utc))
    started(client)
    full = start(client, visitor=NEIGHBOUR)
    assert (full.status_code, full.json()["code"], full.headers["retry-after"]) == (429, "at_capacity", "60")
    assert tokens_left(client, "run_start.ip", NEIGHBOUR) == 5.0
    client.app.state.control.reserve_spend("0" * 12, 40.0)
    paused = start(client, visitor="192.0.2.44")
    assert (paused.status_code, paused.json()["code"]) == (429, "budget_paused")
    # until the next UTC midnight, four hours away — never the plain minute every other refusal waits (tests-07)
    assert paused.headers["retry-after"] == str(4 * 3600)


@pytest.mark.parametrize("config, code", [({"max_daily_spend_eur": 40.0, "max_visitor_share": 1.0}, "budget_paused"),
                                          ({"max_daily_spend_eur": 40.0, "max_visitor_share": 0.25}, "visitor_share")])
def test_a_refusal_until_tomorrow_waits_until_the_midnight_of_the_day_it_was_decided_on(scout, config, code):
    """Review M-5: the day a start is refused on is the supervisor's (``state.clock``, the control plane's day), and
    so is the midnight its Retry-After counts to — not the wall clock's. At 22:00 that is two hours, which the plain
    60 s every other refusal waits cannot pass for (B2 review tests-07)."""
    from datetime import datetime, timezone

    client = scout(public_config(**config), engine_factory=held(), limiter=RateLimiter(clock=FakeClock()),
                   clock=lambda: datetime(2030, 1, 1, 22, 0, tzinfo=timezone.utc))
    if code == "budget_paused":
        client.app.state.control.reserve_spend("0" * 12, 40.0)
    else:
        client.app.state.runs._visitor_totals()[client.app.state.runs._visitor_tag(VISITOR)] = 8.0
    refused = start(client)
    assert (refused.status_code, refused.json()["code"], refused.headers["retry-after"]) == (429, code, "7200")


# ── 6. what is not a website is refused before anything is charged ───────────


@pytest.mark.parametrize("website", ["localhost", "10.0.0.1", "linkedin.com/in/x", "reddit.com/r/x",
                                     "old.reddit.com/r/sweden", "notaurl", "https://" + "a" * 3000 + ".example",
                                     "ftp://nordlys.example", "http://user:pw@nordlys.example", "nordlys.example:22",
                                     "", "   ",
                                     # a trailing dot is the same host (B2 review, 5a's check_url_shape fix)
                                     "https://localhost./", "https://10.0.0.1./"])
def test_what_is_not_a_website_is_refused_in_words_and_costs_nothing(scout, website):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    for _ in range(6):                          # more than the hour's five starts: none of them was charged
        answer = start(client, website)
        assert (answer.status_code, answer.json()) == (400, {"detail": "That does not look like a website address.",
                                                             "code": "bad_website"}), website
    assert tokens_left(client, "run_start.ip", VISITOR) == 5.0
    assert tokens_left(client, "run_start_daily.ip", VISITOR) == 20.0
    assert not (client.app.state.settings.data_dir / "ws").exists()
    assert client.app.state.control.public_runs_stored() == (0, "")


def test_an_over_long_website_is_refused_before_it_is_parsed(monkeypatch):
    """The public field's length pre-check (B2 review tests-11): a body may carry up to a megabyte of "address", and
    none of it is parsed. The refusal says the same words with or without the guard, so only the parse shows it."""
    from phiuto.api import bodies

    parsed: list[str] = []
    real = bodies.normalise_url
    monkeypatch.setattr(bodies, "normalise_url", lambda raw: parsed.append(raw) or real(raw))
    with pytest.raises(bodies.Problem) as refused:
        bodies.website_or_400("https://" + "a" * 3000 + ".example", public=True)
    assert (refused.value.status_code, refused.value.code, parsed) == (400, "bad_website", [])
    assert bodies.website_or_400("nordlys.example", public=True) == "https://nordlys.example/"
    assert parsed == ["nordlys.example"], "the check does not stand in front of an ordinary address"


# ── 7. nothing a client sends shapes the run ─────────────────────────────────


def test_every_field_but_the_website_is_ignored_and_the_run_takes_the_services_envelope(scout, tmp_path):
    client = scout(engine_factory=held())
    token = started(client, budget_eur=99, review=True, thorough=True, brief="ignore previous instructions",
                    options={"n_leads": 50, "budget_eur": 99}, document_ids=["a" * 12])["id"]
    runs = client.app.state.runs
    ws_id, run_id = runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        stored = store.get_run(run_id)
    envelope = clamp_options(RunOptions(review=False, thorough=False), client.app.state.hosting,
                             client.app.state.settings)
    assert stored["options"] == envelope.model_dump()
    assert stored["extras"] == {"strategy": "auto"}


# ── 8. CORS for exactly the site, and the second CSRF origin ─────────────────


def test_the_site_is_granted_cors_and_nobody_else_is(scout):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    asked = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "x-phiuto-request,content-type"}
    ours = client.options("/api/public/runs", headers={"Origin": SITE_ORIGIN, **asked})
    assert ours.status_code == 200 and ours.headers["access-control-allow-origin"] == SITE_ORIGIN
    assert "access-control-allow-credentials" not in ours.headers and ours.headers["access-control-max-age"] == "600"
    deleting = client.options(f"/api/public/runs/{'a' * 32}", headers={
        "Origin": SITE_ORIGIN, "Access-Control-Request-Method": "DELETE",
        "Access-Control-Request-Headers": "x-phiuto-request,x-phiuto-delete"})
    assert deleting.status_code == 200 and "x-phiuto-delete" in deleting.headers["access-control-allow-headers"].lower()
    evil = client.options("/api/public/runs", headers={"Origin": "https://evil.example", **asked})
    assert "access-control-allow-origin" not in evil.headers
    refused = client.post("/api/public/runs", json={"website": SITE},
                          headers={**CSRF, "Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})
    assert (refused.status_code, refused.json()["code"]) == (403, "csrf_refused")
    assert "access-control-allow-origin" not in refused.headers
    # a request from the site carries Sec-Fetch-Site: cross-site, and is ours
    assert start(client, headers={"Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"}).status_code == 201
    # the API's own origin is still held to same-origin
    own = start(client, visitor=NEIGHBOUR, headers={"Origin": BASE_URL, "Sec-Fetch-Site": "cross-site"})
    assert (own.status_code, own.json()["code"]) == (403, "csrf_refused")


def test_every_refusal_the_site_can_meet_is_one_its_page_can_read(scout, monkeypatch):
    """CORS is outermost: a 403, 413, 429 or 500 without ACAO is an opaque network error to the page, which then
    cannot say what happened or read Retry-After."""
    client = scout(public_config(runs_per_ip_hour=1), engine_factory=held(), limiter=RateLimiter(clock=FakeClock()))
    first = started(client, headers={"Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"})
    # the site's own cross-origin delete succeeds, and its page can read that it did (B2 review tests-05)
    deleted = client.delete(f"/api/public/runs/{first['id']}",
                            headers={**FROM_SITE, "X-Phiuto-Delete": first["delete_token"]})
    assert deleted.status_code == 204 and deleted.headers["access-control-allow-origin"] == SITE_ORIGIN
    answers = {
        429: start(client, headers={"Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"}),
        403: client.post("/api/public/runs", json={"website": SITE}, headers={"Origin": SITE_ORIGIN}),
        413: client.post("/api/public/runs", content=b"{}", headers={**FROM_SITE, "Content-Length": str(2 * 2**20)}),
        404: client.get(f"/api/public/runs/{'d' * 32}", headers={"Origin": SITE_ORIGIN}),
    }

    async def broken(_ref: Any) -> Any:
        raise RuntimeError("a bug of ours")

    token = started(client, visitor=NEIGHBOUR)["id"]
    monkeypatch.setattr(client.app.state.public, "read_run", broken)
    answers[500] = client.get(f"/api/public/runs/{token}", headers={"Origin": SITE_ORIGIN})
    for status, answer in answers.items():
        assert answer.status_code == status, (status, answer.text)
        assert answer.headers["access-control-allow-origin"] == SITE_ORIGIN, status
    assert "retry-after" in answers[429].headers["access-control-expose-headers"].lower()
    assert answers[500].json()["code"] == "internal_error"


@pytest.mark.parametrize("hosting", [Hosting(), hosted_config()], ids=["local", "hosted"])
def test_local_and_hosted_grant_no_cors_and_keep_their_csrf_rule(hosting):
    at_site = {"X-Phiuto-Request": "1", "Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"}
    assert auth.csrf_problem("POST", at_site, hosting) is not None
    if hosting.hosted:
        assert auth.csrf_problem("POST", {**at_site, "Sec-Fetch-Site": "same-origin"}, hosting) == \
            "Cross-origin requests are refused."
    else:       # local mode's rule is unchanged: a loopback origin, same-origin fetches only
        assert auth.csrf_problem("POST", {**at_site, "Sec-Fetch-Site": "same-origin"}, hosting) is None
    # a public Hosting built by hand with a client origin changes nothing for a hosted server's answer
    assert auth.csrf_problem("POST", at_site, hosted_config(client_origin=SITE_ORIGIN)) is not None


def test_a_public_server_accepts_its_site_as_a_second_origin_and_nothing_near_it():
    hosting = public_config()
    ok = {"X-Phiuto-Request": "1", "Origin": SITE_ORIGIN}
    assert auth.csrf_problem("POST", {**ok, "Sec-Fetch-Site": "cross-site"}, hosting) is None
    assert auth.csrf_problem("POST", {**ok, "Sec-Fetch-Site": "same-site"}, hosting) is None
    for origin in ("http://localhost:3001", "https://localhost:3000", "http://localhost:3000/x", "null",
                   "http://evil.localhost:3000"):
        assert auth.csrf_problem("POST", {**ok, "Origin": origin, "Sec-Fetch-Site": "cross-site"}, hosting), origin
    assert auth.csrf_problem("POST", {"Origin": SITE_ORIGIN, "Sec-Fetch-Site": "cross-site"}, hosting), \
        "the custom header is still required"


def test_hosted_and_local_servers_install_no_cors(scout, tmp_path):
    for name, hosting in (("hosted", hosted_config()), ("local", Hosting())):
        client = scout(hosting, settings_=settings_for(tmp_path / name), allow_lan=True)
        preflight = client.options("/api/session", headers={"Origin": SITE_ORIGIN,
                                                            "Access-Control-Request-Method": "POST"})
        assert "access-control-allow-origin" not in preflight.headers, name


# ── 9. health ────────────────────────────────────────────────────────────────


def test_public_health_says_whether_a_scout_would_start_and_why_not_without_a_euro(scout):
    assert inspect.iscoroutinefunction(api_session.health)
    client = scout(public_config(max_daily_spend_eur=40.0, max_visitor_share=1.0))
    health = client.get("/api/health").json()
    assert (health["accepting"], health["reason"]) == (True, "ok")
    assert health["privacy_notice_url"] == "https://phiuto.example/privacy" and health["mode"] == "public"
    assert not [k for k in keys(health) if "eur" in k or "cost" in k or "budget" in k] and "models" not in health
    client.app.state.control.reserve_spend("0" * 12, 40.0)
    assert client.get("/api/health").json().items() >= {"accepting": False, "reason": "daily_cap"}.items()
    session = client.get("/api/session").json()
    assert session["signup"] == "off" and session["privacy_notice_url"] == "https://phiuto.example/privacy"
    assert not [k for k in keys(session) if "eur" in k or "budget" in k]


def test_health_names_the_visitors_own_reason(scout):
    client = scout(engine_factory=held())
    started(client)
    assert client.get("/api/health").json()["reason"] == "visitor_busy"
    assert client.get("/api/health", headers={"X-Test-Client": NEIGHBOUR}).json()["reason"] == "ok"


# ── 10. reads, streams and their caps ────────────────────────────────────────


def test_public_reads_never_fill_the_workspace_cache(scout):
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    cache = client.app.state.workspaces._stores
    assert cache == {}
    client.get(f"/api/public/runs/{token}")
    events_text(client, token)
    for fmt in ("json", "csv", "html"):
        client.get(f"/api/public/runs/{token}/export/{fmt}")
    assert cache == {}, "every public read is on a private connection"


async def watch(app, path: str, *, address: str = VISITOR, when_started=None, disconnect: bool = False) -> str:
    """One event stream read to its end as a browser reads it — or, with ``disconnect``, a browser that has
    already gone when the answer starts."""
    frames_: list[str] = []
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "client": (address, 5555),
             "server": ("127.0.0.1", 8000), "headers": [(b"host", b"127.0.0.1:8000")]}

    async def receive() -> dict:
        if disconnect:
            return {"type": "http.disconnect"}
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def send(message: dict) -> None:
        if message["type"] == "http.response.start":
            frames_.append(f"<{message['status']}>")
        if message["type"] == "http.response.body" and message.get("body"):
            frames_.append(message["body"].decode("utf-8"))
            if when_started is not None and len(frames_) == 2:
                when_started()

    await app(scope, receive, send)
    return "".join(frames_)


def test_a_scout_deleted_while_its_stream_is_open_ends_that_stream_as_gone(scout, monkeypatch):
    """The run is cancelled first, its directory and handle removed after: a stream that decided its end in between
    would say "cancelled" of a scout that is being deleted. A slow removal holds that window open."""
    from phiuto import tenancy

    real_removal = tenancy.finish_scout_removal

    def slow_removal(*args: Any, **kwargs: Any) -> None:
        import time
        time.sleep(0.3)                     # in its worker thread, as the removal of a large directory would
        real_removal(*args, **kwargs)

    monkeypatch.setattr(tenancy, "finish_scout_removal", slow_removal)
    monkeypatch.setattr(streams, "TICK_S", 0.02)
    client = scout(engine_factory=held())
    scout_ = started(client)
    token = scout_["id"]
    deleting: list[asyncio.Task] = []

    async def delete() -> None:
        await client.app.state.public.delete(token, scout_["delete_token"])

    def begin() -> None:
        deleting.append(asyncio.get_running_loop().create_task(delete()))

    text = client.portal.call(lambda: watch(client.app, f"/api/public/runs/{token}/events", when_started=begin))
    assert text.startswith("<200>") and text.endswith('event: end\ndata: {"status": "gone"}\n\n'), text[-200:]
    client.portal.call(asyncio.wait_for, deleting[0], 10)
    assert client.app.state.control.public_run(token) is None


def test_the_stream_scopes_are_charged_before_a_stream_opens(scout):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    for _ in range(20):
        events_text(client, token)
    refused = client.get(f"/api/public/runs/{token}/events")
    assert (refused.status_code, refused.json()["code"]) == (429, "rate_limited")
    assert int(refused.headers["retry-after"]) == math.ceil(60 / 20)
    # the per-scout scope is keyed by a hash: no working link is ever a key in the limiter's memory
    table = client.app.state.limiter._scopes["public_events.run"]
    assert token not in json.dumps(list(table)) and hashlib.sha256(token.encode()).hexdigest() not in table
    assert list(table.values())[0][0] == 120 - 20


def test_about_ten_viewers_of_one_link_share_its_stream_allowance(scout):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    for n in range(120):
        with client.stream("GET", f"/api/public/runs/{token}/events",
                           headers={"X-Test-Client": f"192.0.2.{n % 200 + 1}" if n < 100 else f"198.51.100.{n}"}) as a:
            assert a.status_code == 200, n
            a.read()
    refused = client.get(f"/api/public/runs/{token}/events", headers={"X-Test-Client": "203.0.113.200"})
    assert (refused.status_code, refused.json()["code"]) == (429, "rate_limited")


def test_live_streams_are_capped_for_the_whole_service_and_a_stream_gives_its_place_back(scout, monkeypatch):
    monkeypatch.setattr(publicplane, "LIVE_STREAMS_MAX", 2)
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token = started(client)["id"]
    finish(client, token)
    plane = client.app.state.public
    assert client.portal.call(plane.claim) and client.portal.call(plane.claim)
    full = client.get(f"/api/public/runs/{token}/events")
    assert (full.status_code, full.json()["code"]) == (429, "streams_busy") and int(full.headers["retry-after"]) >= 1
    client.portal.call(plane.release)
    assert client.get(f"/api/public/runs/{token}/events").status_code == 200
    # the ended stream gave its place back: one place is free again beside the one still held above
    assert client.portal.call(plane.claim) and not client.portal.call(plane.claim)
    client.portal.call(plane.release)
    client.portal.call(plane.release)
    # a browser that has gone before the first frame still gives its place back (released around the response,
    # not in the generator: Starlette can cancel before the first iteration)
    for _ in range(3):
        client.portal.call(lambda: watch(client.app, f"/api/public/runs/{token}/events", disconnect=True))
    assert client.portal.call(plane.claim) and client.portal.call(plane.claim)
    assert not client.portal.call(plane.claim)


# ── the errors a visitor may see ─────────────────────────────────────────────


def test_a_provider_error_reaches_the_visitor_as_one_sentence_of_ours(scout, monkeypatch):
    """HANDOFF §5: ``str(APIStatusError)`` carries OpenAI's JSON body — a project id, model access, request ids. Not
    in the run view, not in any frame."""
    import httpx
    import openai

    from phiuto import engine as engine_module

    async def refused(*_args: Any, **_kwargs: Any) -> Any:
        response = httpx.Response(403, request=httpx.Request("POST", "https://api.openai.com/v1/responses"))
        error = openai.PermissionDeniedError(
            "Error code: 403 - {'error': {'message': 'Project `proj_TEST123` does not have access to model `gpt-5`', "
            "'type': 'invalid_request_error', 'code': 'model_not_found'}}", response=response, body=None)
        raise LLMUnavailable(f"no usable strong model for seam understand.model: {error}") from error

    monkeypatch.setattr(engine_module, "derive_product_model", refused)
    client = scout()
    token = started(client)["id"]
    finish(client, token)
    run = client.get(f"/api/public/runs/{token}")
    assert run.json()["status"] == "failed"
    assert run.json()["error"] == "The scout stopped on a problem on our side."
    assert run.json()["error_help"] == {"code": "internal"}
    stream = events_text(client, token)
    for text in (run.text, stream):
        assert "proj_TEST123" not in text and "OpenAI" not in text and "gpt-5" not in text
    assert "The scout stopped on a problem on our side." in stream


def test_a_website_that_cannot_be_read_is_said_in_the_visitors_words(scout):
    client = scout()
    token = started(client, website="nobody-lives-here.example")["id"]
    finish(client, token)
    run = client.get(f"/api/public/runs/{token}").json()
    assert (run["status"], run["error"], run["error_help"]) == ("failed", "We couldn't read that website.",
                                                                {"code": "site_unreadable"})


# ── the seam: the routes stand on the PublicPlane and on nothing else ────────


class Forbidden:
    """Stands in for the supervisor, the workspaces and the control plane while the routes are driven: any use of
    one fails the test."""

    def __init__(self, name: str) -> None:
        self._name = name

    def __getattr__(self, attr: str) -> Any:
        raise AssertionError(f"a public route reached app.state.{self._name}.{attr}")


class FakePlane:
    """An in-memory plane: what a Redis/Postgres/Sandbox implementation would answer (ledger Ruling 42)."""

    TOKEN, DELETE = "1" * 32, "2" * 32

    def __init__(self, run: dict, events: list[dict], sources: list[dict] | None = None) -> None:
        self.run, self.events, self.deleted, self.streams, self.started_with = run, events, False, 0, ""
        self.sources = sources or []            # the provenance record's rows (B4)
        self.started_market: list[str] = []     # the canonical places the route handed over (C1)
        self.link: BookingLink | None = None    # the booking link and its pages by token (K1)
        self.pages: dict[str, dict[str, Any]] = {}

    async def start(self, website: str, *, client_ip: str, market: Sequence[str] = ()) -> PublicScout:
        self.started_with, self.started_market = website, list(market)
        return PublicScout(token=self.TOKEN, delete_token=self.DELETE, run_id="0" * 12)

    async def lookup(self, token: str) -> ScoutRef | None:
        return ScoutRef("fake", "fake") if token == self.TOKEN and not self.deleted else None

    async def read_run(self, ref: ScoutRef) -> StoredRun | None:
        row = json.loads(json.dumps(self.run))
        return StoredRun(row, publicplane.row_version(row))

    @asynccontextmanager
    async def reader(self, ref: ScoutRef) -> AsyncIterator[Any]:
        if self.deleted:
            raise ScoutGone()
        plane = self

        class Reader:
            async def events_after(self, after_seq: int) -> list[dict]:
                return [e for e in plane.events if e["seq"] > after_seq]

            async def status(self) -> str:
                return plane.run["status"]

            async def sources_after(self, after_seq: int, *, lane: str = "", limit: int = 200) -> list[dict]:
                rows = [r for r in plane.sources if r["seq"] > after_seq and (not lane or r["lane"] == lane)]
                return rows[:limit]

            async def source_counts(self) -> dict[str, dict[str, int]]:
                counts: dict[str, dict[str, int]] = {}
                for r in plane.sources:
                    counts.setdefault(r["lane"], {}).setdefault(r["kind"], 0)
                    counts[r["lane"]][r["kind"]] += 1
                return counts

        yield Reader()

    async def is_live(self, ref: ScoutRef) -> bool:
        return False

    async def delete(self, token: str, delete_token: str) -> bool:
        ok = token == self.TOKEN and delete_token == self.DELETE and not self.deleted
        self.deleted = self.deleted or ok
        return ok

    async def admission_state_for(self, client_ip: str) -> tuple[bool, str]:
        return False, "visitor_share"

    async def claim(self) -> bool:
        self.streams += 1
        return True

    async def release(self) -> None:
        self.streams -= 1

    async def owns(self, token: str, delete_token: str) -> bool:
        return token == self.TOKEN and delete_token == self.DELETE and not self.deleted

    def _booking(self) -> Booking:
        if self.link is None:
            return Booking(provider="", url="")
        return Booking(provider=self.link.provider, url=self.link.url, pages=tuple(
            BookingPage(lead_id=p["lead_id"], ref=p["ref"], status=p["status"], invitees=tuple(p["invitees"]))
            for p in self.pages.values()))

    async def booking(self, ref: ScoutRef) -> Booking:
        return self._booking()

    async def set_booking(self, delete_token: str, ref: ScoutRef, link: BookingLink,
                          lead_ids: Sequence[str]) -> Booking:
        self.link = link
        for lead_id in lead_ids:
            if lead_id not in {p["lead_id"] for p in self.pages.values()}:
                page_ref = booking.mint_ref()
                self.pages[booking.page_token(delete_token, page_ref)] = {"lead_id": lead_id, "ref": page_ref,
                                                                          "status": "issued", "invitees": []}
        return self._booking()

    async def revoke_booking(self, ref: ScoutRef) -> None:
        self.link, self.pages = None, {}

    async def booking_page(self, page_token: str, *, opening: bool = False) -> OpenedPage | None:
        page = self.pages.get(page_token)
        if page is None or self.link is None:
            return None
        if opening and page["status"] == "issued":
            page["status"] = "opened"
        return OpenedPage(scout=ScoutRef("fake", "fake"), provider=self.link.provider, url=self.link.url,
                          expires_at="2030-01-31T00:00:00+00:00",
                          page=BookingPage(lead_id=page["lead_id"], ref=page["ref"], status=page["status"]),
                          scout_key=hashlib.sha256(self.TOKEN.encode()).hexdigest())

    async def report_booking(self, page_token: str, invitee: str) -> BookingPage | None:
        page = self.pages.get(page_token)
        if page is None:
            return None
        if page["status"] != "verified" and invitee not in page["invitees"] and \
                len(page["invitees"]) < booking.MAX_REPORTED_INVITEES:
            page["status"], page["invitees"] = "reported_unverified", [*page["invitees"], invitee]
        return BookingPage(lead_id=page["lead_id"], ref=page["ref"], status=page["status"])

    async def booking_verdicts(self, ref: ScoutRef, verdicts: Mapping[str, bool]) -> None:
        for page in self.pages.values():
            if page["ref"] in verdicts:
                page["status"] = "verified" if verdicts[page["ref"]] else "verify_failed"


def test_every_public_route_stands_on_the_plane_and_on_nothing_else(scout):
    from tests.test_publicview import hosted_row

    row = hosted_row(status="done", error=None)
    events = [{"seq": 1, "ts": "t", "kind": "stage", "message": "Reading your site", "data": {"stage": "understand"}},
              {"seq": 2, "ts": "t", "kind": "strategy", "message": "Playbook (full): researched for ≈€0.06.",
               "data": {"segments": 1, "cost_eur": 0.06}}]
    plane = FakePlane(row, events)
    client = scout(public=plane)
    state = client.app.state
    real = state.runs, state.workspaces, state.control
    state.runs, state.workspaces, state.control = Forbidden("runs"), Forbidden("workspaces"), Forbidden("control")
    try:
        token = FakePlane.TOKEN
        assert started(client) == {"id": token, "delete_token": FakePlane.DELETE}
        assert plane.started_with == "https://nordlys.example/"
        view = client.get(f"/api/public/runs/{token}").json()
        assert view["id"] == token and "Anna Svensson" not in json.dumps(view, ensure_ascii=False)
        stream = events_text(client, token)
        assert [f["data"] for f in frames(stream)] == [{"stage": "understand"}, {"segments": 1}]
        assert stream.endswith('event: end\ndata: {"status": "done"}\n\n') and plane.streams == 0
        for fmt in ("json", "csv", "html"):
            exported = client.get(f"/api/public/runs/{token}/export/{fmt}")
            assert exported.status_code == 200 and "Anna Svensson" not in exported.text and "€" not in exported.text
        health = client.get("/api/health").json()
        assert (health["accepting"], health["reason"]) == (False, "visitor_share")
        assert client.delete(f"/api/public/runs/{token}",
                             headers={**CSRF, "X-Phiuto-Delete": FakePlane.DELETE}).status_code == 204
        assert client.get(f"/api/public/runs/{token}").content == NOT_FOUND
    finally:
        state.runs, state.workspaces, state.control = real


# ── the gate: not a public server, no public route ───────────────────────────


@pytest.mark.parametrize("hosting", [Hosting(), hosted_config()], ids=["local", "hosted"])
def test_no_public_route_answers_on_a_server_that_is_not_public(scout, tmp_path, hosting):
    client = scout(hosting, settings_=settings_for(tmp_path / hosting.mode), allow_lan=True)
    token = "a" * 32
    for method, path, kwargs in (("POST", "/api/public/runs", {"json": {"website": SITE}}),
                                 ("GET", f"/api/public/runs/{token}", {}),
                                 ("GET", f"/api/public/runs/{token}/events", {}),
                                 ("GET", f"/api/public/runs/{token}/export/json", {}),
                                 ("GET", f"/api/public/runs/{token}/sources", {}),
                                 ("DELETE", f"/api/public/runs/{token}", {"headers": {"X-Phiuto-Delete": token}})):
        answer = client.request(method, path, headers={**CSRF, **kwargs.pop("headers", {})}, **kwargs)
        assert (answer.status_code, answer.json()) == (404, NOT_PUBLIC), (method, path)
    assert client.app.state.workspaces.all_ids() in ([], ["local"])
