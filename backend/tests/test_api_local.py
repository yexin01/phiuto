"""Local mode through ``create_app`` — the regression net for what the demo has always done
(docs/adr/0009), now that the same routes also serve the hosted product (docs/adr/0011).

One golden run over HTTP on the offline fixtures: start, stream, read, export, mark, erase. Then the
two guards that keep a loopback demo a loopback demo, and the things local mode must NOT grow: a
control-plane file, accounts, a pepper of its own."""

from __future__ import annotations

import json
import sqlite3
import stat

import pytest
from fastapi import FastAPI

from phiuto.config import Settings
from phiuto.store import Store
from tests.conftest import CSRF, SITE, await_status

PERSON, PERSON_DOMAIN = "Karin Lindqvist-Testperson", "hallsta-verkstad.example"
LEGACY_HEALTH_KEYS = {"version", "offline", "has_key", "ready", "default_n_leads", "max_n_leads", "budget_eur",
                      "max_minutes", "models", "outcome_marks", "demo_website"}


@pytest.fixture
def client(serve):
    return serve()


@pytest.fixture
def finished(client) -> str:
    started = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 4}}, headers=CSRF)
    assert started.status_code == 200, started.text
    run_id = started.json()["run_id"]
    await_status(client, run_id, "done")
    return run_id


def test_health_keeps_every_key_the_first_ui_reads_and_adds_the_mode(client):
    health = client.get("/api/health").json()
    assert LEGACY_HEALTH_KEYS <= set(health)
    assert (health["mode"], health["offline"], health["ready"], health["demo_website"]) == ("local", True, True, SITE)
    assert health["has_key"] is False and health["models"] == {"strong": "auto", "fast": "auto"}
    assert "workspace" not in health and "user" not in health      # the public part only


def test_the_session_is_never_401_and_local_mode_has_one_synthetic_workspace(client):
    session = client.get("/api/session")
    assert session.status_code == 200 and "set-cookie" not in session.headers       # no cookie in local mode
    body = session.json()
    assert (body["mode"], body["authenticated"], body["key_source"], body["signup"]) == ("local", True, "env", "off")
    assert body["workspace"] == {"id": "local", "name": "This machine", "website": "", "profile": {}}
    assert body["user"] == {"email": ""}
    assert set(body["limits"]) == {"upload_max_bytes", "max_documents", "max_budget_eur", "max_minutes", "max_n_leads"}
    assert set(body["defaults"]) == {"n_leads", "budget_eur", "max_minutes"} and body["terms_version"]


def test_a_golden_run_over_the_api_streams_ends_and_exports(client, finished, settings):
    stream = client.get(f"/api/runs/{finished}/events")
    assert stream.status_code == 200 and stream.headers["content-type"].startswith("text/event-stream")
    assert stream.text.rstrip().endswith('event: end\ndata: {"status": "done"}')
    ids = [int(line[4:]) for line in stream.text.splitlines() if line.startswith("id: ")]
    assert ids == sorted(ids) and ids[0] == 1
    # a reconnecting browser resumes where it was: by query and by Last-Event-ID, whichever is later
    resumed = client.get(f"/api/runs/{finished}/events?after={ids[-2]}").text
    assert [line for line in resumed.splitlines() if line.startswith("id: ")] == [f"id: {ids[-1]}"]
    assert "id: " not in client.get(f"/api/runs/{finished}/events", headers={"Last-Event-ID": str(ids[-1])}).text

    run = client.get(f"/api/runs/{finished}").json()
    assert run["status"] == "done" and run["result"]["leads"] and run["model"] and run["goal"]
    assert (run["documents"], run["error_help"], run["error"]) == ([], None, None)
    assert run["extras"]["workspace_id"] == "local" and run["extras"]["strategy"] == "auto"
    assert [r["id"] for r in client.get("/api/runs").json()] == [finished]

    exported = client.get(f"/api/runs/{finished}/export/json")
    assert exported.headers["content-disposition"] == f'attachment; filename="phiuto-leads-{finished}.json"'
    assert {"website", "model", "goal", "plan", "result", "outcomes"} <= set(exported.json())
    # (deliver.to_csv may open with a UTF-8 byte-order mark, which is how a spreadsheet knows the encoding)
    assert client.get(f"/api/runs/{finished}/export/csv").text.lstrip("﻿").splitlines()[0].startswith("rank,")
    assert client.get(f"/api/runs/{finished}/export/html").text.startswith("<!doctype html>")
    assert client.get(f"/api/runs/{finished}/export/xml").status_code == 404
    # it ran in the data dir itself, where `python -m phiuto run` and every earlier version look
    assert Store(settings.db_path).get_run(finished)["status"] == "done"

def test_a_run_whose_done_line_was_never_written_still_ends_its_stream(serve, monkeypatch):
    real = Store.add_event

    def add_event(self: Store, run_id: str, kind: str, *args, **kwargs) -> int:
        if kind == "done":
            raise sqlite3.OperationalError("database is locked")
        return real(self, run_id, kind, *args, **kwargs)
    monkeypatch.setattr(Store, "add_event", add_event)
    client = serve()

    run_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 4}}, headers=CSRF).json()["run_id"]
    await_status(client, run_id, "done")
    stream = client.get(f"/api/runs/{run_id}/events").text

    assert '"kind": "done"' not in stream and stream.rstrip().endswith('event: end\ndata: {"status": "done"}')


def test_an_outcome_mark_is_stored_and_a_made_up_one_is_refused(client, finished):
    lead = client.get(f"/api/runs/{finished}").json()["result"]["leads"][0]["id"]
    marked = client.post(f"/api/runs/{finished}/leads/{lead}/outcome", json={"mark": "meeting"}, headers=CSRF)
    assert marked.json() == {"ok": True}
    assert client.get(f"/api/runs/{finished}").json()["outcomes"] == {lead: "meeting"}
    refused = client.post(f"/api/runs/{finished}/leads/{lead}/outcome", json={"mark": "ghosted"}, headers=CSRF)
    assert refused.status_code == 400 and "meeting" in refused.json()["detail"]
    assert client.post(f"/api/runs/{'0' * 12}/leads/{lead}/outcome", json={"mark": "won"}, headers=CSRF).status_code == 404


def test_erasing_a_person_rewrites_the_run_and_keeps_the_pepper_the_file_already_had(client, finished, settings):
    assert PERSON in json.dumps(client.get(f"/api/runs/{finished}").json(), ensure_ascii=False)
    erased = client.post("/api/erase", json={"name": PERSON, "domain": PERSON_DOMAIN}, headers=CSRF)
    assert erased.status_code == 200 and erased.json()["runs_rewritten"] == 1          # the key the first UI reads
    # the three the report has always carried, and whatever else it rewrote
    assert set(erased.json()) == {"runs_rewritten", "people_removed", "payloads_purged", "feature_rows"}
    assert "Karin" not in json.dumps(client.get(f"/api/runs/{finished}").json(), ensure_ascii=False)
    assert client.post("/api/erase", json={"name": " ", "domain": PERSON_DOMAIN}, headers=CSRF).status_code == 400
    # the same hash every other opener of var/phiuto.sqlite3 computes: `python -m phiuto run` must not re-collect her
    assert Store(settings.db_path).is_erased(PERSON, PERSON_DOMAIN)
    # and local mode grew no control plane to do it
    assert not (settings.data_dir / "control.sqlite3").exists() and not (settings.data_dir / "ws").exists()


def test_an_erasure_filed_before_this_server_existed_still_holds(serve, settings):
    Store(settings.db_path).erase_person(PERSON, PERSON_DOMAIN)       # the demo as it was: a bare Store on the file
    client = serve()
    started = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 4}}, headers=CSRF).json()["run_id"]
    await_status(client, started, "done")
    assert "Karin" not in json.dumps(client.get(f"/api/runs/{started}").json()["result"], ensure_ascii=False)


def test_only_loopback_names_are_answered(client):
    for host in ("evil.example", "127.0.0.1.evil.example", "phiuto.example:8000", ""):
        refused = client.get("/api/health", headers={"Host": host})
        assert refused.status_code == 421 and refused.json()["code"] == "host_refused"
    for host in ("localhost:8000", "127.0.0.1", "[::1]:8000"):
        assert client.get("/api/health", headers={"Host": host}).status_code == 200
    # a platform's health check arrives with an IP for a Host: exempt, and it says nothing
    assert client.get("/healthz", headers={"Host": "10.0.0.7"}).json() == {"ok": True}


def _peer(settings, address: str, hosting=None, **state):
    """An app whose every request comes from ``address`` — what uvicorn reports as the peer."""
    from starlette.testclient import TestClient

    from phiuto.hosting import Hosting
    from phiuto.server import create_app

    app = create_app(settings, hosting or Hosting())
    app.state.client_ip_header, app.state.allow_lan = "", False     # whatever the developer's shell says
    for name, value in state.items():
        setattr(app.state, name, value)
    base = "http://127.0.0.1:8000" if hosting is not None else "http://localhost:8000"
    return TestClient(app, base_url=base, client=(address, 5555))


def test_local_mode_answers_this_machine_only_whatever_the_host_header_says(settings, monkeypatch):
    """Found by review: the Host check was all there was, and a Host header is whatever a non-browser
    client writes — while the image serves local mode on 0.0.0.0. From another machine, with
    ``Host: localhost``, the session said authenticated, the export answered and a run started."""
    with _peer(settings, "203.0.113.9") as lan:
        for method, path in (("GET", "/api/session"), ("GET", "/api/workspace/export"), ("POST", "/api/runs"),
                             ("GET", "/"), ("GET", "/healthz"), ("GET", "/ui/app.js")):
            refused = lan.request(method, path, headers=CSRF, json={"website": SITE, "options": {"n_leads": 1}}
                                  if method == "POST" else None)
            assert (refused.status_code, refused.json()["code"]) == (403, "peer_refused"), (method, path)
            sentence = refused.json()["detail"]
            assert "PHIUTO_ALLOW_LAN" in sentence and "tunnel that has its own sign-in" in sentence
            assert refused.headers["x-content-type-options"]
        assert lan.app.state.workspaces.store_for("local").list_runs() == [], "nothing was started"
    for address in ("127.0.0.1", "127.0.0.53", "::1", "::ffff:127.0.0.1", "testclient"):
        with _peer(settings, address) as own:
            assert own.get("/api/session").json()["authenticated"] is True, address
    for address in ("192.168.1.20", "10.0.0.7", "::ffff:192.168.1.20", "fe80::1%eth0", "0.0.0.0"):
        with _peer(settings, address) as other:
            assert other.get("/api/session").status_code == 403, address
    # the operator's opt-in drops the peer check, and only that (the next test); create_app reads it from the environment
    with _peer(settings, "192.168.1.20", allow_lan=True) as opted_in:
        assert opted_in.get("/api/session").status_code == 200
    import phiuto.server as server
    from phiuto.hosting import Hosting

    for value, allowed in (("1", True), ("yes", True), ("0", False), ("", False)):
        monkeypatch.setattr(server, "load_env", lambda: {"PHIUTO_ALLOW_LAN": value})
        assert server.create_app(settings, Hosting()).state.allow_lan is allowed, value
    # hosted mode is for peers on the internet: its guards are accounts and the host allow-list
    from tests.conftest import hosted_config

    with _peer(settings, "203.0.113.9", hosting=hosted_config()) as internet:
        assert internet.get("/api/session").status_code == 200


def test_the_lan_switch_is_for_a_published_port_and_opens_nothing_to_another_device(settings):
    """``PHIUTO_ALLOW_LAN`` lets in a peer that is not loopback: a container's published port, reached from its own host
    with a loopback address. Another device's browser sends the LAN address as Host, and local mode, which has no
    sign-in, refuses it."""
    with _peer(settings, "172.17.0.1", allow_lan=True) as published:        # the Docker host, as a container sees it
        assert published.get("/api/session").json()["authenticated"] is True
    lan_address = {**CSRF, "Host": "192.168.1.5:8000", "Origin": "http://192.168.1.5:8000"}
    with _peer(settings, "192.168.1.20", allow_lan=True) as device:
        for method, path in (("GET", "/"), ("GET", "/api/session"), ("POST", "/api/runs")):
            refused = device.request(method, path, headers=lan_address,
                                     json={"website": SITE} if method == "POST" else None)
            assert (refused.status_code, refused.json()["code"]) == (421, "host_refused"), (method, path)
        assert device.app.state.workspaces.store_for("local").list_runs() == []


def test_a_state_changing_request_now_needs_the_csrf_header(client):
    body = {"website": SITE, "options": {"n_leads": 2}}
    bare = client.post("/api/runs", json=body)
    assert bare.status_code == 403 and "X-Phiuto-Request" in bare.json()["detail"]
    foreign = client.post("/api/runs", json=body, headers={**CSRF, "Origin": "https://evil.example"})
    assert foreign.status_code == 403 and foreign.json()["detail"] == "Cross-origin requests are refused."
    assert client.get("/api/runs").json() == []                       # neither of them started anything
    assert client.post("/api/runs", json=body, headers={**CSRF, "Origin": "http://localhost:8000"}).status_code == 200


def test_local_mode_has_no_accounts_and_cannot_delete_its_workspace(client):
    for path, body in (("/api/auth/signup", {"email": "karin@nordlys.example", "password": "x" * 12}),
                       ("/api/auth/login", {"email": "karin@nordlys.example", "password": "x" * 12}),
                       ("/api/auth/reset", {"token": "t", "password": "x" * 12}),
                       ("/api/auth/password", {"current": "x" * 12, "new": "y" * 12})):
        refused = client.post(path, json=body, headers=CSRF)
        assert (refused.status_code, refused.json()["code"]) == (404, "local_mode"), path
    assert client.request("DELETE", "/api/workspace", json={"password": "x" * 12}, headers=CSRF).status_code == 404
    assert client.post("/api/auth/logout", headers=CSRF).json() == {"ok": True}


def test_without_a_key_a_run_is_refused_with_the_sentence_that_says_what_to_do(serve, tmp_path):
    """The one refusal ``_admit`` still has (spec §4.2): local mode is the founder's own demo, and the
    key is the only thing standing between it and a run — this is now the ONLY reason a local run is
    ever refused for lacking a key, so its sentence has to be right."""
    client = serve(settings_=Settings(offline=False, data_dir=tmp_path, per_domain_interval_s=0.0))
    assert client.get("/api/health").json()["ready"] is False
    refused = client.post("/api/runs", json={"website": SITE}, headers=CSRF)
    assert refused.status_code == 400 and "OPENAI_API_KEY is not set" in refused.json()["detail"]
    assert client.post("/api/runs", json={"website": "not a website"}, headers=CSRF).json()["detail"] == \
        "That does not look like a website address."


def test_the_local_workspace_remembers_its_name_and_default_options(client, settings):
    patched = client.patch("/api/workspace", headers=CSRF,
                           json={"name": "  Nordlys  AB ", "website": "nordlys.example",
                                 "profile": {"n_leads": 5000, "geographies": ["SE"], "budget_eur": 1e9}})
    assert patched.status_code == 200
    assert patched.json()["name"] == "Nordlys AB" and patched.json()["website"] == "https://nordlys.example/"
    assert patched.json()["profile"] == {"budget_eur": 25.0, "geographies": ["SE"], "n_leads": 50}      # clamped
    assert client.get("/api/session").json()["workspace"]["name"] == "Nordlys AB"
    saved = settings.data_dir / "workspace.json"
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600 and json.loads(saved.read_text())["name"] == "Nordlys AB"
    assert client.get("/api/workspace").json()["usage"] == {"documents": 0, "documents_bytes": 0, "active_runs": 0}
    bad = client.patch("/api/workspace", headers=CSRF, json={"profile": {"n_leads": "many"}})
    assert bad.status_code == 422 and bad.json()["errors"][0]["field"] == "body.profile.n_leads"


def test_there_is_no_api_documentation_endpoint_and_the_ui_is_served(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
    index = client.get("/")
    assert index.status_code == 200 and "text/html" in index.headers["content-type"]
    assert client.get("/ui/app.js").status_code == 200
    assert "frame-ancestors 'none'" in index.headers["content-security-policy"]


def test_uvicorn_still_finds_the_app_at_the_module_level(monkeypatch, settings):
    """``uvicorn phiuto.server:app`` — built on first use, so importing the module reads no environment."""
    import phiuto.server as server
    from phiuto.hosting import Hosting

    monkeypatch.setattr(server, "_app", None)
    monkeypatch.setattr(server, "get_settings", lambda: settings)
    monkeypatch.setattr(server, "load_hosting", Hosting)
    app = server.app
    assert isinstance(app, FastAPI) and server.app is app and app.state.settings is settings
    with pytest.raises(AttributeError):
        server.no_such_thing


def test_an_erasure_is_refused_for_one_letter_and_says_to_file_again_when_a_database_is_locked(client, monkeypatch):
    refused = client.post("/api/erase", json={"name": "A", "domain": PERSON_DOMAIN}, headers=CSRF)
    assert refused.status_code == 400 and "at least two letters" in refused.json()["detail"]
    # a company's name in the address box once answered "Erased." and blocked nobody
    refused = client.post("/api/erase", json={"name": PERSON, "domain": "Varmland Stal"}, headers=CSRF)
    assert (refused.status_code, refused.json()["code"]) == (400, "bad_erasure")
    assert "web address" in refused.json()["detail"]

    def locked(*_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(Store, "erase_person_report", locked)
    said = client.post("/api/erase", json={"name": PERSON, "domain": PERSON_DOMAIN}, headers=CSRF)
    assert said.status_code == 503 and said.json()["code"] == "erasure_unfinished"
    assert "File it again" in said.json()["detail"]
