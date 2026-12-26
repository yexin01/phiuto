"""Two clients on one server (docs/adr/0011; spec §5.2 "Authorisation").

The workspace comes from the session and only from the session, and isolation is by file — so a
neighbour's run or document id is not "forbidden", it **does not exist**: 404, never 403, and
nothing about the neighbour changes. The matrix below is built by walking ``app.routes``: a new
route with an id in its path fails this file until someone has said what a stranger's request to
it looks like."""

from __future__ import annotations

import json

import pytest
from fastapi.routing import APIRoute
from starlette.routing import Mount

from tests import docbuild as build
from tests.conftest import SITE, Tenant, hosted_config, join, wait_until

PDF = b"%PDF-1.7\n%synthetic\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
KARIN, SVEN = "karin@nordlys.example", "sven@dalarna-mekan.example"
PERSON, PERSON_DOMAIN = "Karin Lindqvist-Testperson", "hallsta-verkstad.example"

# What a stranger sends to every route that names something by id. ``{run_id}`` is filled with the
# victim's PARKED run (so approve and cancel would really do something), ``{doc_id}`` with the
# victim's PDF that still waits for its transcription (so transcribe would), ``{lead_id}`` with one
# of the victim's leads, ``{fmt}`` with a real format.
MATRIX: dict[tuple[str, str], dict] = {
    ("GET", "/api/documents/{doc_id}/text"): {},
    ("PATCH", "/api/documents/{doc_id}"): {"json": {"kind": "targets"}},
    ("DELETE", "/api/documents/{doc_id}"): {},
    ("POST", "/api/documents/{doc_id}/transcribe"): {},
    ("GET", "/api/runs/{run_id}"): {},
    ("GET", "/api/runs/{run_id}/events"): {},
    ("POST", "/api/runs/{run_id}/approve"): {"json": {"stage": "model", "options": {"n_leads": 1}}},
    ("POST", "/api/runs/{run_id}/cancel"): {},
    ("POST", "/api/runs/{run_id}/continue"): {"json": {}},      # the victim's finished run has nothing to continue: 409
    ("POST", "/api/runs/{run_id}/leads/{lead_id}/outcome"): {"json": {"mark": "won"}},
    ("DELETE", "/api/runs/{run_id}/leads/{lead_id}/outcome"): {},
    ("POST", "/api/runs/{run_id}/leads/{lead_id}/maps-check"): {},      # off when hosted: the owner gets a 409
    ("DELETE", "/api/runs/{run_id}/leads/{lead_id}/maps-check"): {},
    ("GET", "/api/runs/{run_id}/export/{fmt}"): {},
    ("GET", "/api/runs/{run_id}/export/crm/{preset}"): {},
    ("GET", "/api/runs/{run_id}/sources"): {},
    ("PATCH", "/api/watches/{watch_id}"): {"json": {"budget_eur": 1}},
    ("DELETE", "/api/watches/{watch_id}"): {},
    ("POST", "/api/watches/{watch_id}/approve"): {"json": {"confirm": True}},
    ("POST", "/api/watches/{watch_id}/pause"): {},
    ("POST", "/api/watches/{watch_id}/resume"): {},
    ("POST", "/api/watches/{watch_id}/run"): {},
    ("GET", "/api/runs/{run_id}/lessons"): {},
}
# local mode only: on a hosted server the owner gets the same 404 (tests/test_watch.py holds their isolation by file)
OFF_WHEN_HOSTED = {route for route in MATRIX if route[1].startswith("/api/watches")}


def upload(tenant: Tenant, name: str, data: bytes, kind: str = "material") -> dict:
    added = tenant.put("/api/documents", params={"name": name, "kind": kind}, content=data)
    assert added.status_code == 201, added.text
    return added.json()


class Workspace:
    """One tenant with something of everything: a finished run, a run parked at its review pause, a
    customer list, and a PDF waiting to be read."""

    def __init__(self, client, email: str, name: str) -> None:
        self.tenant = join(client, email, name)
        self.id = self.tenant.workspace_id
        self.finished = self.tenant.run_to("done", options={"n_leads": 4})
        self.parked = self.tenant.run_to("awaiting_user", options={"n_leads": 3, "review": True})
        self.customers = upload(self.tenant, f"kunder-{name}.csv", build.customer_csv() + name.encode(), "customers")
        self.pdf = upload(self.tenant, f"deck-{name}.pdf", PDF + name.encode())
        self.lead = self.tenant.get(f"/api/runs/{self.finished}").json()["result"]["leads"][0]["id"]
        self.directory = client.app.state.workspaces.dir_for(self.id)

    def snapshot(self) -> str:
        """Everything the API says about this workspace, plus what is on disk beside its database."""
        t = self.tenant
        runs = t.get("/api/runs").json()
        state = {"runs": runs, "rows": [t.get(f"/api/runs/{r['id']}").json() for r in runs],
                 "documents": t.get("/api/documents").json(),
                 "texts": [t.get(f"/api/documents/{d['id']}/text").json() for d in t.get("/api/documents").json()],
                 "uploads": sorted(p.name for p in (self.directory / "uploads").iterdir())}
        return json.dumps(state, sort_keys=True, ensure_ascii=False)


@pytest.fixture
def pair(serve):
    client = serve(hosted_config())
    return client, Workspace(client, KARIN, "Nordlys AB"), Workspace(client, SVEN, "Dalarna Mekan AB")


def routes_with_an_id(app, *, public: bool = False) -> list[tuple[str, str]]:
    """The routes that name something by id: the account routes (by a run or document id, walked by the matrix
    below) or — ``public`` — the anonymous scout's, by a share token (``/api/public/``, walked by the public matrix
    at the end of this file). Every route is installed in every mode, so the two walks split the one list."""
    found = []
    for route in app.routes:
        if isinstance(route, Mount):
            continue
        # anything else that is not a plain route (an included router, say) would hide its routes from this walk
        assert isinstance(route, APIRoute), f"{type(route).__name__} in app.routes cannot be checked for isolation"
        if "{" in route.path and route.path.startswith("/api/public/") is public:
            found += [(method, route.path) for method in sorted(route.methods - {"HEAD", "OPTIONS"})]
    return found


def test_every_route_that_takes_an_id_answers_404_to_a_stranger_and_changes_nothing(pair):
    client, victim, stranger = pair
    routes = routes_with_an_id(client.app)
    assert len(routes) >= 10
    missing = [route for route in routes if route not in MATRIX]
    assert not missing, f"new routes with an id in the path are not in the cross-tenant matrix: {missing}"
    assert not [route for route in MATRIX if route not in routes], "the matrix names a route that no longer exists"

    before = victim.snapshot()
    for (method, path), request in MATRIX.items():
        for run_id in (victim.parked, victim.finished):
            url = path.format(run_id=run_id, doc_id=victim.pdf["id"], lead_id=victim.lead, fmt="json", preset="hubspot",
                              watch_id="0123456789ab")
            answer = stranger.tenant.request(method, url, **request)
            assert answer.status_code == 404, (method, url, answer.status_code, answer.text)
            assert answer.json()["code"] == "not_found" and victim.id not in answer.text
        url = path.format(run_id=victim.finished, doc_id=victim.customers["id"], lead_id=victim.lead, fmt="csv",
                          preset="hubspot", watch_id="0123456789ab")
        assert stranger.tenant.request(method, url, **request).status_code == 404, (method, url)
    assert victim.snapshot() == before, "a stranger's request changed the victim's workspace"
    assert client.app.state.runs.live_run_ids(victim.id) == [victim.parked], "the victim's run is still parked"

    # positive control: the very same requests, from the owner, are NOT 404 — so the 404s above mean something
    for (method, path), request in MATRIX.items():
        if method == "DELETE" or path.endswith("/cancel"):
            continue                                                  # kept for last: they end what the others need
        if (method, path) in OFF_WHEN_HOSTED:
            continue
        url = path.format(run_id=victim.finished, doc_id=victim.pdf["id"], lead_id=victim.lead, fmt="json", preset="hubspot")
        assert victim.tenant.request(method, url, **request).status_code in {200, 409}, (method, url)
    assert victim.tenant.post(f"/api/runs/{victim.parked}/cancel").json() == {"ok": True}
    assert victim.tenant.delete(f"/api/documents/{victim.customers['id']}").json() == {"ok": True}


# Every route WITHOUT an id in its path: it answers without a session, or it acts on the caller's own
# workspace — which one the session says. A new route fails the walk below until it is put in one.
PUBLIC = {("GET", "/"), ("GET", "/healthz"), ("GET", "/api/session"), ("GET", "/api/health"),
          ("POST", "/api/auth/signup"), ("POST", "/api/auth/login"), ("POST", "/api/auth/logout"),
          ("POST", "/api/auth/reset"), ("POST", "/api/public/runs"), ("POST", "/api/public/brief")}
SCOPED = {("GET", "/api/runs"), ("POST", "/api/runs"), ("GET", "/api/documents"), ("PUT", "/api/documents"),
          ("GET", "/api/workspace"), ("PATCH", "/api/workspace"), ("DELETE", "/api/workspace"),
          ("GET", "/api/workspace/export"), ("GET", "/api/strategy"), ("GET", "/api/strategy/export.md"),
          ("POST", "/api/erase"), ("POST", "/api/auth/password"),
          ("GET", "/api/memory"), ("POST", "/api/memory/forget"), ("POST", "/api/memory/snooze"),
          ("GET", "/api/spend"), ("GET", "/api/rules"), ("POST", "/api/rules/activate"), ("POST", "/api/rules/retire"),
          ("POST", "/api/rules/dismiss")}
# the local demo's own routes: a hosted server answers them 404 to everybody, signed in or not
LOCAL_ONLY = {("GET", "/api/watches"), ("POST", "/api/watches")}


def test_every_route_without_an_id_is_public_or_acts_on_the_callers_own_workspace_only(pair):
    from phiuto.models import ProductModel
    from phiuto.strategy import GtmStrategy, to_markdown

    client, victim, stranger = pair
    plain = [(method, route.path) for route in client.app.routes if isinstance(route, APIRoute) and "{" not in route.path
             for method in sorted(route.methods - {"HEAD", "OPTIONS"})]
    listed = PUBLIC | SCOPED | LOCAL_ONLY
    unlisted = [route for route in plain if route not in listed]
    assert not unlisted, f"new routes without an id are neither public nor listed as workspace-scoped: {unlisted}"
    assert not [route for route in listed if route not in plain], "a listed route no longer exists"
    for method, path in sorted(LOCAL_ONLY):
        for who in (Tenant(client), stranger.tenant):
            assert who.request(method, path, json={"run_id": victim.finished}).status_code == 404, (method, path)
    for method, path in sorted(SCOPED):                               # none of them answers without a session
        assert Tenant(client).request(method, path, json={}).status_code == 401, (method, path)

    control, stores = client.app.state.control, client.app.state.workspaces
    before = (victim.snapshot(), victim.tenant.get("/api/workspace").json(), victim.tenant.get("/api/strategy").json(),
              victim.tenant.get("/api/strategy/export.md").text, control.recent_audit(victim.id))
    t = stranger.tenant
    assert t.patch("/api/workspace", json={"name": "Grannen AB", "website": "grannen.example",
                                           "profile": {"n_leads": 7}}).status_code == 200
    assert t.post("/api/erase", json={"name": PERSON, "domain": PERSON_DOMAIN}).status_code == 200
    theirs = t.get("/api/strategy").json()
    assert theirs["id"] == stores.store_for(stranger.id).latest_strategy()["id"] != before[2]["id"]
    run = stores.store_for(stranger.id).get_run(stranger.finished)
    expected = to_markdown(GtmStrategy.model_validate(run["strategy"]), ProductModel.model_validate(run["model"]))
    assert t.get("/api/strategy/export.md").text == expected, "the playbook exported is the caller's own"
    after = (victim.snapshot(), victim.tenant.get("/api/workspace").json(), victim.tenant.get("/api/strategy").json(),
             victim.tenant.get("/api/strategy/export.md").text, control.recent_audit(victim.id))
    assert after == before, "a stranger's workspace-scoped requests changed something of the victim's"
    assert {row["action"] for row in control.recent_audit(stranger.id)} >= {"workspace.updated", "person.erased"}


def test_lists_exports_and_run_starts_only_ever_see_the_callers_own_rows(pair):
    client, a, b = pair
    for mine, theirs in ((a, b), (b, a)):
        t = mine.tenant
        assert {r["id"] for r in t.get("/api/runs").json()} == {mine.finished, mine.parked}
        assert {d["id"] for d in t.get("/api/documents").json()} == {mine.customers["id"], mine.pdf["id"]}
        exported = t.get("/api/workspace/export").text
        assert mine.finished in exported and mine.customers["id"] in exported
        for foreign in (theirs.finished, theirs.parked, theirs.customers["id"], theirs.pdf["id"], theirs.id):
            assert foreign not in exported
        assert t.get("/api/workspace").json()["id"] == mine.id
        # naming a neighbour's document when starting a run: it does not exist, and no run is started
        t.post(f"/api/runs/{mine.parked}/cancel")
        wait_until(lambda: client.app.state.runs.active(mine.id) == 0)
        stolen = t.post("/api/runs", json={"website": SITE, "document_ids": [theirs.customers["id"]]})
        assert stolen.status_code == 404 and len(t.get("/api/runs").json()) == 2
    # and on disk: two directories, two databases, neither holding the other's ids
    assert a.directory != b.directory and a.directory.parent == b.directory.parent
    client.app.state.workspaces.close_all()              # checkpoints the WAL, so the main files are whole
    for mine, theirs in ((a, b), (b, a)):
        blob = (mine.directory / "phiuto.sqlite3").read_bytes()
        assert mine.finished.encode() in blob and theirs.finished.encode() not in blob


def test_a_session_cannot_be_pointed_at_another_workspace(pair):
    _client, a, b = pair
    for extra in ({"params": {"workspace_id": b.id, "workspace": b.id}},
                  {"headers": {"X-Workspace": b.id, "X-Workspace-Id": b.id}}):
        assert {r["id"] for r in a.tenant.get("/api/runs", **extra).json()} == {a.finished, a.parked}
    started = a.tenant.post(f"/api/runs/{a.parked}/cancel", json={"workspace_id": b.id})
    assert started.json() == {"ok": True} and len(b.tenant.get("/api/runs").json()) == 2


def test_an_erasure_is_scoped_to_the_workspace_and_suppresses_collection_everywhere(pair):
    client, a, b = pair
    def holds(ws: Workspace, run: str) -> bool:
        return "Karin" in json.dumps(ws.tenant.get(f"/api/runs/{run}").json()["result"], ensure_ascii=False)

    assert holds(a, a.finished) and holds(b, b.finished), "both workspaces found the same public person"

    erased = a.tenant.post("/api/erase", json={"name": PERSON, "domain": PERSON_DOMAIN})
    assert erased.status_code == 200 and erased.json()["runs_rewritten"] == 1
    assert not holds(a, a.finished)
    assert holds(b, b.finished), "scoped: a request made in A does not rewrite what B already holds"

    # globally suppressing: B can never COLLECT her again — and because that reaches a workspace
    # that never asked for it, the index says A asked, and the operator can lift it (ADR-0011)
    stores, control = client.app.state.workspaces, client.app.state.control
    assert stores.store_for(b.id).is_erased(PERSON, PERSON_DOMAIN) and stores.store_for(a.id).is_erased(PERSON, PERSON_DOMAIN)
    person = stores.store_for(a.id).person_hash(PERSON, PERSON_DOMAIN)
    assert control.erasure_source(person) == a.id and control.list_erasures(b.id) == []
    b.tenant.post(f"/api/runs/{b.parked}/cancel")
    wait_until(lambda: client.app.state.runs.active(b.id) == 0)
    again = b.tenant.run_to("done", options={"n_leads": 4})
    assert not holds(b, again), "a run started in B after the erasure does not bring her back"
    audit = control.recent_audit(a.id)[0]
    assert audit["action"] == "person.erased" and set(audit["detail"]) == {
        "runs_rewritten", "people_removed", "payloads_purged", "feature_rows"}
    assert "fingerprints_failed" not in audit["detail"], "the fingerprint store really was cleared"
    assert "Karin" not in json.dumps(control.recent_audit(), ensure_ascii=False)
    assert control.recent_audit(b.id)[0]["action"] != "person.erased"


def test_the_prose_beside_the_erasure_says_what_the_index_now_records():
    """The index used to be anonymous and three places said so in words. Binding the workspace id
    into every ``on_erase`` call made those sentences the opposite of the code, and a comment that
    contradicts the code beside it is how the next reader undoes the change. The claim is corrected,
    not dropped: ``identity/12:349`` is still the constraint this departs from, and the departure is
    still what bounds one workspace blanking another's results."""
    from pathlib import Path

    from phiuto import auth, server
    from phiuto.api import workspace

    prose = "\n".join(Path(module.__file__).read_text(encoding="utf-8") for module in (server, auth, workspace))
    for stale in ("without saying who asked", "keeps no record of who asked", "says nothing about who asked"):
        assert stale not in prose, f"the erasure prose still calls the index anonymous: {stale!r}"
    assert prose.count("identity/12:349") >= 2, "a departure that no longer cites what it departs from"


# ── the anonymous scout's routes (/api/public/*; architecture plan §5 rule 12) ────
# Public mode has no tenants: a share token IS the capability to read one scout, and a delete token the capability
# to delete it. So the stranger here holds no token of the victim's: a malformed one, a well-formed one this server
# never issued, the victim's DELETE token used as a share token, and another scout's delete token. Every one of them
# answers the same bytes, and nothing of the victim's changes.
def _calendly_token() -> str:
    from tests.test_booking import calendly_token

    return calendly_token()


_BOOKED = {"event_uri": "https://api.calendly.com/scheduled_events/3f1c9a2e-5b7d-4c11-9e2a-6d8f0b4a7c21",
           "invitee_uri": "https://api.calendly.com/scheduled_events/3f1c9a2e-5b7d-4c11-9e2a-6d8f0b4a7c21/invitees/"
                          "9b0e7d64-2c3a-4f5e-8a1b-0c9d8e7f6a5b"}
PUBLIC_MATRIX: dict[tuple[str, str], dict] = {
    ("GET", "/api/public/runs/{token}"): {},
    ("GET", "/api/public/runs/{token}/events"): {},
    ("GET", "/api/public/runs/{token}/export/{fmt}"): {},
    ("GET", "/api/public/runs/{token}/sources"): {},
    ("DELETE", "/api/public/runs/{token}"): {},
    # the owner's mark on a company of the scout
    ("POST", "/api/public/runs/{token}/leads/{lead_id}/feedback"): {"json": {"mark": "good_fit"}},
    # booking links (K1): the owner's three, the share link's one — the share token's family, /runs/{token} (K1f) —
    # and a booking page's two, each by its own token
    ("GET", "/api/public/runs/{token}/booking"): {},
    ("PUT", "/api/public/runs/{token}/booking"): {"json": {"url": "https://calendly.com/anna/30min"}},
    ("DELETE", "/api/public/runs/{token}/booking"): {},
    ("POST", "/api/public/runs/{token}/booking/verify"): {"json": {"calendly_token": _calendly_token()}},
    ("GET", "/api/public/book/{btoken}"): {},
    ("POST", "/api/public/book/{btoken}/report"): {"json": {"provider": "calendly", "ids": _BOOKED}},
}
NO_SUCH_SCOUT = b'{"detail":"There is no such scout.","code":"not_found"}'


def test_every_public_route_that_takes_a_token_answers_one_404_to_a_token_that_is_not_the_scouts(serve, settings):
    from phiuto.auth import RateLimiter
    from tests.conftest import CSRF, FakeClock
    from tests.test_public_mode import held, public_config

    client = serve(public_config(), settings_=settings, engine_factory=held(), limiter=RateLimiter(clock=FakeClock()),
                   client_ip_header="X-Test-Client")
    scouts = []
    for n, visitor in enumerate(("203.0.113.9", "198.51.100.7")):
        answer = client.post("/api/public/runs", json={"website": SITE}, headers={**CSRF, "X-Test-Client": visitor})
        assert answer.status_code == 201, answer.text
        scouts.append(answer.json())
    victim, other = scouts
    routes = routes_with_an_id(client.app, public=True)
    assert sorted(routes) == sorted(PUBLIC_MATRIX), "a public route with a token is missing from the public matrix"
    assert routes_with_an_id(client.app) and not [r for r in routes_with_an_id(client.app) if "public" in r[1]]

    def snapshot() -> str:
        return client.get(f"/api/public/runs/{victim['id']}", headers={"X-Test-Client": "192.0.2.1"}).text

    before = snapshot()
    strangers = ("not-a-token", "a" * 32, victim["delete_token"], other["delete_token"])
    for (method, path), request in PUBLIC_MATRIX.items():
        for n, token in enumerate(strangers):
            url = path.format(token=token, btoken=token, fmt="json", lead_id="a" * 12)
            answer = client.request(method, url, headers={**CSRF, "X-Test-Client": f"192.0.2.{n + 10}",
                                                          "X-Phiuto-Delete": victim["delete_token"]}, **request)
            assert (answer.status_code, answer.content) == (404, NO_SUCH_SCOUT), (method, url)
        # the victim's own token with ANOTHER scout's delete token: the one wrong-credential case left
        if method == "DELETE" or path.endswith("/feedback"):
            url = path.format(token=victim["id"], lead_id="a" * 12)
            answer = client.request(method, url, headers={**CSRF, "X-Phiuto-Delete": other["delete_token"]}, **request)
            assert (answer.status_code, answer.content) == (404, NO_SUCH_SCOUT), url
    assert snapshot() == before, "a stranger's request changed the victim's scout"
    assert client.app.state.runs.public_lookup(victim["id"]) is not None


def test_no_public_route_answers_on_a_hosted_server(pair):
    """Every route is installed in every mode; on a server that is not public each /api/public/* route is one 404,
    before it reads anything — here with well-formed requests, so the gate is what answers."""
    client, victim, _stranger = pair
    public = [(method, route.path) for route in client.app.routes if isinstance(route, APIRoute)
              and route.path.startswith("/api/public/") for method in sorted(route.methods - {"HEAD", "OPTIONS"})]
    assert len(public) == 14, public
    for method, path in public:
        url = path.format(token="a" * 32, btoken="a" * 32, fmt="json", lead_id="a" * 12)
        answer = victim.tenant.request(method, url, json={"website": SITE}, headers={"X-Phiuto-Delete": "b" * 32})
        assert (answer.status_code, answer.json()) == (404, {"detail": "This service does not serve public scouts.",
                                                             "code": "not_public"}), (method, path)
