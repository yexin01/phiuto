"""Hosted mode through ``create_app`` (docs/adr/0011; spec §5–§8): accounts and sessions, the request
guards, documents, the workspace, run start and review — on offline fixtures and an injected clock.
No network, no key, no real person.

Isolation between tenants is ``test_isolation.py``; restarts and caps are ``test_lifecycle.py``."""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import re
import sqlite3
import stat
import string
from datetime import datetime, timedelta, timezone

import pytest

from phiuto import auth
from phiuto.api import documents as api_documents
from phiuto.api import middleware as api_middleware
from phiuto.api import responses as api_responses
from phiuto.api import runs as api_runs
from phiuto.api import workspace as api_workspace
from phiuto.auth import RateLimiter
from phiuto.config import FAST_MODELS, STRONG_MODELS, Settings
from phiuto.hosting import TERMS_VERSION
from phiuto.server import MAX_JSON_BODY, recruiting_refusal
from tests import docbuild as build
from tests.conftest import (BASE_URL, CSRF, PASSWORD, SITE, FakeClock, Tenant, await_status, canary_key, hosted_config,
                            join, service_secret, wait_until)

PDF = b"%PDF-1.7\n%synthetic\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
KARIN, SVEN = "karin@nordlys.example", "sven@dalarna-mekan.example"
SECURITY_HEADERS = {"content-security-policy", "x-content-type-options", "referrer-policy", "permissions-policy",
                    "cross-origin-opener-policy", "strict-transport-security"}


@pytest.fixture
def client(serve):
    return serve(hosted_config())


# ── the session, sign-up, sign-in ────────────────────────────────────────────


def test_nobody_is_signed_in_and_the_session_says_so_without_a_401(client, serve, tmp_path):
    body = client.get("/api/session").json()
    assert (body["mode"], body["authenticated"], body["user"], body["workspace"]) == ("hosted", False, None, None)
    # the key is always the operator's own, whether the fixtures are offline or a server is live
    assert (body["key_source"], body["signup"], body["terms_version"], body["ready"]) == ("env", "invite", TERMS_VERSION, True)
    # key_source is a bare constant now, not a branch — this second, non-offline app pins that a LIVE
    # hosted server cannot quietly reintroduce the old offline/live (env/client) split. offline=False
    # means this app's boot runs the Task 4 key check, so it needs a key that passes it: a canary key
    # and a mocked provider that accepts it — never a real key, never real network.
    import httpx

    def accept(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": STRONG_MODELS[0], "object": "model", "created": 1, "owned_by": "system"},
                {"id": FAST_MODELS[0], "object": "model", "created": 1, "owned_by": "system"}]})
        return httpx.Response(200, json={
            "id": "resp_1", "object": "response", "created_at": 1, "status": "incomplete", "model": "x", "output": [],
            "incomplete_details": {"reason": "max_output_tokens"}, "parallel_tool_calls": True, "tool_choice": "auto",
            "tools": [], "usage": {"input_tokens": 7, "output_tokens": 16, "total_tokens": 23,
                                   "input_tokens_details": {"cached_tokens": 0},
                                   "output_tokens_details": {"reasoning_tokens": 16}}})

    live = serve(hosted_config(), settings_=Settings(offline=False, data_dir=tmp_path / "live", openai_api_key=canary_key()),
                key_check_client=httpx.AsyncClient(transport=httpx.MockTransport(accept)))
    assert live.get("/api/session").json()["key_source"] == "env"
    assert body["limits"]["upload_max_bytes"] == 25 * 1024 * 1024
    assert client.get("/api/health").json()["mode"] == "hosted"
    for method, path in (("GET", "/api/runs"), ("GET", "/api/workspace"), ("GET", "/api/documents"),
                         ("POST", "/api/erase"), ("GET", "/api/strategy"),
                         ("GET", "/api/workspace/export"), ("PUT", "/api/documents?name=a.txt")):
        refused = client.request(method, path, headers=CSRF, json={"name": "x", "domain": "y.example"})
        assert (refused.status_code, refused.json()["code"]) == (401, "sign_in"), path
    assert client.get("/healthz").json() == {"ok": True}


def test_the_session_says_nothing_about_keys_or_money(client):
    karin = join(client, KARIN)
    session = karin.get("/api/session").json()
    # /api/health spreads _public_session and is itself unauthenticated in hosted mode (PUBLIC in
    # test_isolation.py) — the same claim must hold for an anonymous caller of the OTHER public route,
    # not just the session one, or the property this test proves is narrower than its name says
    health = client.get("/api/health").json()
    for gone in ("has_key", "budget_eur", "max_minutes", "default_n_leads", "max_n_leads"):
        assert gone not in json.dumps(session), gone
        assert gone not in json.dumps(health), gone
    # POST goes through karin (CSRF header): unflagged, it is refused by the CSRF guard before routing
    # ever runs, which would say 403 whether or not the route exists — not the question this asks
    assert client.get("/api/key/check").status_code == 404 and karin.post("/api/key/check").status_code == 404


def test_signing_up_takes_an_invitation_a_real_address_a_real_password_and_the_terms(serve, monkeypatch):
    clock = FakeClock()
    client = serve(hosted_config(), limiter=RateLimiter(clock=clock))
    control = client.app.state.control
    hashed: list[str] = []
    real = auth.hash_password_async

    async def spy(password: str) -> str:
        hashed.append("one scrypt")
        return await real(password)
    monkeypatch.setattr(auth, "hash_password_async", spy)
    invite = control.create_invite(workspace_name="Nordlys AB")
    visitor = Tenant(client)
    good = {"email": KARIN, "password": PASSWORD, "invite": invite, "accept_terms": True}
    for change, status, code in (({"email": "karin"}, 400, "invalid_account"), ({"password": "short"}, 400, "invalid_account"),
                                 ({"password": KARIN}, 400, "invalid_account"), ({"accept_terms": False}, 400, "terms_required"),
                                 ({"invite": None}, 403, "invite_required"), ({"invite": "made-up"}, 400, "invite_invalid")):
        refused = visitor.post("/api/auth/signup", json={**good, **change})
        assert (refused.status_code, refused.json()["code"]) == (status, code), change
        clock.advance(3600)                       # sign-up is 5 an hour per address; this test is not about that
    assert hashed == [], "every refusal came before a scrypt was spent"
    assert control.peek_invite(invite) is not None and control.list_workspaces() == []

    signed = visitor.post("/api/auth/signup", json={**good, "email": "  Karin@Nordlys.example "})
    assert signed.status_code == 200 and hashed == ["one scrypt"]
    cookie = signed.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie and "domain=" not in cookie
    body = signed.json()
    assert body["authenticated"] and body["user"] == {"email": KARIN} and body["workspace"]["name"] == "Nordlys AB"
    workspace = control.get_workspace(body["workspace"]["id"])
    assert workspace.terms_version == TERMS_VERSION and workspace.terms_accepted_at
    assert [row["action"] for row in control.recent_audit(workspace.id)] == ["user.signed_up"]
    assert PASSWORD not in json.dumps(control.recent_audit()) and KARIN not in json.dumps(control.recent_audit())

    # an invitation works once; a taken address refuses WITHOUT burning the next invitation
    assert visitor.post("/api/auth/signup", json={**good, "email": SVEN}).json()["code"] == "invite_invalid"
    second = control.create_invite(workspace_name="Dalarna Mekan AB")
    taken = visitor.post("/api/auth/signup", json={**good, "invite": second})
    assert (taken.status_code, taken.json()["code"]) == (409, "email_taken") and control.peek_invite(second) is not None


def test_open_sign_up_needs_no_invitation_when_the_operator_says_so(serve):
    client = serve(hosted_config(signup="open"))
    signed = Tenant(client).post("/api/auth/signup", json={"email": KARIN, "password": PASSWORD, "accept_terms": True,
                                                           "workspace_name": "Nordlys AB"})
    assert signed.status_code == 200 and signed.json()["workspace"]["name"] == "Nordlys AB"


def test_signing_in_and_out(client):
    karin = join(client, KARIN)
    visitor = Tenant(client)
    for email, password in ((KARIN, "not the password"), ("nobody@nordlys.example", PASSWORD)):
        refused = visitor.post("/api/auth/login", json={"email": email, "password": password})
        assert (refused.status_code, refused.json()["detail"]) == (401, "That e-mail address and password do not match.")
    phone = Tenant(client).adopt(visitor.post("/api/auth/login", json={"email": KARIN.upper(), "password": PASSWORD}))
    assert phone.cookie != karin.cookie and phone.get("/api/session").json()["user"] == {"email": KARIN}
    assert client.app.state.control.get_user_by_email(KARIN).last_login_at

    out = phone.post("/api/auth/logout")
    assert out.json() == {"ok": True} and 'phiuto_session=""' in out.headers["set-cookie"]
    assert phone.get("/api/runs").status_code == 401 and phone.get("/api/session").json()["authenticated"] is False
    assert karin.get("/api/runs").status_code == 200, "signing out one device leaves the other signed in"
    actions = [row["action"] for row in client.app.state.control.recent_audit(karin.workspace_id)]
    assert actions[:2] == ["user.logged_out", "user.logged_in"]

    # a disabled workspace cannot sign in, and is not told why
    client.app.state.control.set_workspace_status(karin.workspace_id, "disabled")
    assert visitor.post("/api/auth/login", json={"email": KARIN, "password": PASSWORD}).status_code == 401


def test_a_session_slides_while_it_is_used_and_still_ends_after_its_absolute_lifetime(serve):
    now = [datetime(2026, 9, 21, 12, 0, tzinfo=timezone.utc)]
    client = serve(hosted_config(session_days=14, session_max_days=90), clock=lambda: now[0])
    karin = join(client, KARIN)
    born = now[0]
    while now[0] + timedelta(days=13) < born + timedelta(days=90):
        now[0] += timedelta(days=13)                              # used once a fortnight: sliding keeps it alive …
        session = karin.get("/api/session")
        assert session.json()["authenticated"], now[0]
        assert "phiuto_session=" in session.headers["set-cookie"], "the browser's cookie slides with the row"
    row = client.app.state.control.get_session(karin.cookie.split("=", 1)[1])[0]
    assert datetime.fromisoformat(row.expires_at) == born + timedelta(days=90), "… but never past its absolute end"
    now[0] = born + timedelta(days=90, seconds=1)
    assert karin.get("/api/session").json()["authenticated"] is False
    assert karin.get("/api/runs").status_code == 401

    idle = Tenant(client).adopt(Tenant(client).post("/api/auth/login", json={"email": KARIN, "password": PASSWORD}))
    now[0] += timedelta(days=14, seconds=1)                           # and an unused one ends after session_days
    assert idle.get("/api/runs").status_code == 401


def test_changing_the_password_needs_the_old_one_and_signs_the_other_devices_out(client):
    laptop = join(client, KARIN)
    phone = Tenant(client).adopt(Tenant(client).post("/api/auth/login", json={"email": KARIN, "password": PASSWORD}))
    new = "en helt annan lösenfras"
    wrong = laptop.post("/api/auth/password", json={"current": "not it at all", "new": new})
    assert (wrong.status_code, wrong.json()["code"]) == (403, "wrong_password")
    assert laptop.post("/api/auth/password", json={"current": PASSWORD, "new": "short"}).status_code == 400
    copied = Tenant(client, laptop.cookie)          # a copy of THIS browser's cookie (an extension, a shared machine)
    changed = laptop.post("/api/auth/password", json={"current": PASSWORD, "new": new})
    assert changed.json() == {"ok": True, "other_sessions_ended": 1}
    assert copied.get("/api/runs").status_code == 401, "the session that made the change is replaced, not kept"
    laptop.adopt(changed)                           # … by the fresh one in the answer's cookie
    assert laptop.cookie != copied.cookie and laptop.get("/api/runs").status_code == 200
    assert phone.get("/api/runs").status_code == 401
    visitor = Tenant(client)
    assert visitor.post("/api/auth/login", json={"email": KARIN, "password": PASSWORD}).status_code == 401
    assert visitor.post("/api/auth/login", json={"email": KARIN, "password": new}).status_code == 200


def test_an_operator_issued_reset_link_works_once_and_signs_everyone_out(client):
    karin = join(client, KARIN)
    control = client.app.state.control
    token = control.create_reset(control.get_user_by_email(KARIN).id)
    visitor, new = Tenant(client), "ny lösenfras efter reset"
    assert visitor.post("/api/auth/reset", json={"token": "made-up", "password": new}).json()["code"] == "reset_refused"
    weak = visitor.post("/api/auth/reset", json={"token": token, "password": "short"})
    assert weak.status_code == 400 and "at least 10 characters" in weak.json()["detail"]      # and the link survives it
    assert visitor.post("/api/auth/reset", json={"token": token, "password": new}).json() == {"ok": True}
    assert karin.get("/api/runs").status_code == 401, "a reset signs the account out everywhere"
    assert visitor.post("/api/auth/reset", json={"token": token, "password": "a third password"}).status_code == 400
    assert visitor.post("/api/auth/login", json={"email": KARIN, "password": new}).status_code == 200
    assert "user.password_reset" in [row["action"] for row in control.recent_audit()]


# ── documents ────────────────────────────────────────────────────────────────


def upload(tenant: Tenant, name: str, data: bytes, kind: str = "material"):
    return tenant.put("/api/documents", params={"name": name, "kind": kind}, content=data,
                      headers={"Content-Type": "application/octet-stream"})


def test_a_customer_list_is_stored_as_companies_and_nothing_else(client):
    karin = join(client, KARIN)
    added = upload(karin, "../../kunder 2026.csv", build.customer_csv(), "customers")
    assert added.status_code == 201, added.text
    doc = added.json()
    assert (doc["name"], doc["kind"], doc["doc_type"], doc["status"], doc["provenance"]) == \
        ("kunder 2026.csv", "customers", "csv", "ready", "parsed")
    assert doc["duplicate"] is False and doc["bytes"] == len(build.customer_csv()) and "text" not in doc
    assert [d["id"] for d in karin.get("/api/documents").json()] == [doc["id"]]

    kept = karin.get(f"/api/documents/{doc['id']}/text").json()
    assert "Hallsta Verkstad AB" in kept["text"] and "dalarna-mekan.example" in kept["text"] and kept["truncated"] is False
    everything = json.dumps(client.app.state.workspaces.store_for(karin.workspace_id).export_all(), ensure_ascii=False)
    for person in build.PLANTED_PEOPLE:
        assert person not in kept["text"] and person not in everything, person
    assert not any(client.app.state.workspaces.uploads_dir(karin.workspace_id).iterdir()), "no original is kept of a list"

    # the same bytes again are the same document: read once, stored once
    again = upload(karin, "kopia.csv", build.customer_csv(), "targets")
    assert again.status_code == 200 and again.json()["duplicate"] and again.json()["id"] == doc["id"]
    assert len(karin.get("/api/documents").json()) == 1

    # a list may move between the list kinds — what was kept is the same company list …
    assert karin.patch(f"/api/documents/{doc['id']}", json={"kind": "exclusions"}).json()["kind"] == "exclusions"
    # … and nowhere else: the reduced text cannot be un-reduced
    locked = karin.patch(f"/api/documents/{doc['id']}", json={"kind": "material"})
    assert locked.status_code == 409 and locked.json()["detail"].startswith("Delete it and upload it again as material")
    assert karin.patch(f"/api/documents/{doc['id']}", json={"kind": "spreadsheet"}).status_code == 422

    assert karin.delete(f"/api/documents/{doc['id']}").json() == {"ok": True}
    assert karin.get("/api/documents").json() == [] and karin.get(f"/api/documents/{doc['id']}/text").status_code == 404


def test_a_table_kept_as_material_is_told_what_the_reduction_really_did(client):
    """A table uploaded with no kind is reduced like a lost-deals table. The warning must say what
    happened to THIS file: a table under no header Phiuto knows had no column dropped by name, and
    saying "labelled person columns were dropped" would be untrue."""
    from phiuto import documents

    karin = join(client, KARIN)
    labelled = upload(karin, "forlorade.csv", b"Kontaktperson,Bolag,Belopp\nSven Fiktivsson,Hallsta Verkstad AB,120000\n")
    assert labelled.status_code == 201
    assert documents.TABLE_KEPT_WITHOUT_PEOPLE in labelled.json()["warnings"]
    assert documents.TABLE_NOT_REDUCED not in labelled.json()["warnings"]
    kept = karin.get(f"/api/documents/{labelled.json()['id']}/text").json()["text"]
    assert "Sven Fiktivsson" not in kept and "Hallsta Verkstad AB" in kept

    headerless = upload(karin, "tabell.csv", b"Acme Gjuteri AB,Stockholm,2024,12\nDalarna Mekan AB,Falun,2023,8\n")
    assert headerless.status_code == 201
    warnings = headerless.json()["warnings"]
    assert documents.TABLE_NOT_REDUCED in warnings, warnings
    assert documents.TABLE_KEPT_WITHOUT_PEOPLE not in warnings, "nothing was dropped by name — do not claim it was"


def test_material_cannot_become_a_list_either(client):
    karin = join(client, KARIN)
    doc = upload(karin, "one-pager.docx", build.docx_bytes()).json()
    assert doc["doc_type"] == "docx" and karin.get(f"/api/documents/{doc['id']}/text").json()["chars"] > 0
    assert karin.patch(f"/api/documents/{doc['id']}", json={"kind": "customers"}).status_code == 409
    assert karin.patch(f"/api/documents/{doc['id']}", json={"kind": "material"}).status_code == 200     # no change is fine


def asgi_put(client, tenant: Tenant, query: str, chunks: list[bytes]) -> tuple[int, dict, int]:
    """One PUT driven straight into the ASGI app, chunk by chunk with no Content-Length — the way a
    server hands a streamed body over. (TestClient reads a whole request body before it calls the
    app, so it cannot show WHEN the app stopped reading.) Returns status, JSON body, chunks taken."""
    taken, sent = 0, []

    async def call() -> None:
        nonlocal taken
        waiting = iter(chunks)

        async def receive() -> dict:
            nonlocal taken
            chunk = next(waiting, None)
            if chunk is None:
                return {"type": "http.request", "body": b"", "more_body": False}
            taken += 1
            return {"type": "http.request", "body": chunk, "more_body": True}

        async def send(message: dict) -> None:
            sent.append(message)

        headers = {"host": "127.0.0.1:8000", "x-phiuto-request": "1", "cookie": tenant.cookie,
                   "content-type": "application/octet-stream"}
        await client.app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "PUT",
                          "scheme": "http", "path": "/api/documents", "raw_path": b"/api/documents",
                          "query_string": query.encode(), "root_path": "", "client": ("198.51.100.7", 50_000),
                          "server": ("127.0.0.1", 8000),
                          "headers": [(k.encode(), v.encode()) for k, v in headers.items()]}, receive, send)

    client.portal.call(call)
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return sent[0]["status"], json.loads(body), taken


def test_an_upload_is_cut_off_the_moment_it_passes_the_cap(serve):
    client = serve(hosted_config(upload_max_bytes=64 * 1024))
    karin = join(client, KARIN)
    # a thousand 16 KiB chunks and no Content-Length: only a RUNNING count can stop this
    status, body, taken = asgi_put(client, karin, "name=stor.txt", [b"x" * (16 * 1024)] * 1000)
    assert (status, body["code"]) == (413, "upload_too_large")
    assert taken == 5, "four chunks fit under the cap; the fifth passed it and not one more was read"
    status, body, taken = asgi_put(client, karin, "name=lagom.txt&kind=targets", [b"Nordlys AB\n"] * 3)
    assert (status, body["kind"], taken) == (201, "targets", 3)
    declared = upload(karin, "stor.txt", b"x" * (64 * 1024 + 1))
    assert declared.status_code == 413 and len(karin.get("/api/documents").json()) == 1
    assert upload(karin, "lagom2.txt", b"Dalarna Mekan AB\n" * 100).status_code == 201
    assert upload(karin, "tom.txt", b"").status_code == 400
    assert karin.put("/api/documents", params={"name": "a.txt", "kind": "spreadsheet"}, content=b"x").status_code == 422


@pytest.mark.parametrize("kind", ["customers", "targets", "exclusions", "lost_deals"])
def test_a_pdf_is_refused_for_every_list_kind(client, kind):
    refused = upload(join(client, KARIN), "kunder.pdf", PDF, kind)
    assert refused.status_code == 415
    assert refused.json()["detail"] == ("Upload a list as CSV or XLSX — a PDF list cannot have its person columns "
                                        "removed before it is read.")


@pytest.mark.parametrize("name, data, says", [
    ("makro.docx", build.macro_docx, "macro"), ("bomb.docx", build.bomb_by_ratio, ""),
    ("bomb2.docx", build.bomb_by_declared_size, ""), ("gammal.doc", build.cfb_bytes, "legacy Office"),
    ("xxe.docx", build.xxe_docx, ""), ("program.pdf", build.exe_bytes, "program")])
def test_a_hostile_file_is_refused_with_415_and_a_sentence(client, name, data, says):
    karin = join(client, KARIN)
    refused = upload(karin, name, data())
    assert refused.status_code == 415 and refused.json()["code"] == "document_refused", refused.text
    assert says.lower() in refused.json()["detail"].lower() and karin.get("/api/documents").json() == []


def test_the_document_and_byte_quotas_hold(serve):
    client = serve(hosted_config(max_documents=2, workspace_upload_bytes=3_000))
    karin = join(client, KARIN)
    assert upload(karin, "a.txt", b"Nordlys AB " * 100).status_code == 201
    full = upload(karin, "b.txt", b"Dalarna Mekan AB " * 200)
    assert (full.status_code, full.json()["code"]) == (409, "workspace_full")
    assert upload(karin, "c.txt", b"Hallsta Verkstad AB").status_code == 201
    many = upload(karin, "d.txt", b"x")
    assert (many.status_code, many.json()["code"]) == (409, "too_many_documents")


def test_a_pdf_waits_for_its_transcription_and_its_original_goes_when_the_text_is_stored(client):
    karin = join(client, KARIN)
    doc = upload(karin, "nordlys-one-pager.pdf", PDF).json()
    assert (doc["status"], doc["provenance"], doc["chars"]) == ("needs_transcription", "", 0)
    uploads = client.app.state.workspaces.uploads_dir(karin.workspace_id)
    original = uploads / doc["sha256"]
    assert original.read_bytes() == PDF
    assert stat.S_IMODE(original.stat().st_mode) == 0o600 and stat.S_IMODE(uploads.stat().st_mode) == 0o700
    assert [p.name for p in uploads.iterdir()] == [doc["sha256"]], "no partial file is left behind"

    read = karin.post(f"/api/documents/{doc['id']}/transcribe")
    assert read.status_code == 200, read.text
    assert (read.json()["status"], read.json()["provenance"]) == ("ready", "model_transcript")
    assert "CSRD reporting software" in karin.get(f"/api/documents/{doc['id']}/text").json()["text"]
    assert not original.exists(), "the original is deleted the moment its transcript is stored"
    assert karin.post(f"/api/documents/{doc['id']}/transcribe").status_code == 409
    audit = client.app.state.control.recent_audit(karin.workspace_id)[0]
    assert audit["action"] == "document.transcribed" and set(audit["detail"]) == {"document_id", "chars", "cost_eur"}

    waiting = upload(karin, "deck.pdf", PDF + b"%second\n").json()
    assert (uploads / waiting["sha256"]).exists()
    karin.delete(f"/api/documents/{waiting['id']}")
    assert not (uploads / waiting["sha256"]).exists(), "deleting the document deletes its original"


class Unreadable:
    """A model that reads nothing out of the PDF — a scan. ``documents.transcribe_pdf`` turns that
    into a ``DocumentRefused``, and it refuses the same bytes the same way every time."""

    calls = 0
    closed = 0

    def __init__(self, settings, budget_eur: float) -> None:
        from phiuto.llm import Meter

        self.meter = Meter(budget_eur=budget_eur, settings=settings)

    async def aclose(self) -> None:
        Unreadable.closed += 1

    async def structured(self, seam, system, user, schema, *, tier="fast", max_output_tokens=None):
        from phiuto.documents import DocTranscriptOut

        Unreadable.calls += 1
        self.meter.add(seam, FAST_MODELS[0], 1_000, 10)
        return DocTranscriptOut(pages=[], complete=True, note="")


def test_a_pdf_the_model_can_read_nothing_from_is_recorded_refused_and_not_paid_for_again(serve):
    """Before, a deterministic refusal left the row at ``needs_transcription``: the client could pay
    for the identical doomed call as often as the rate limiter allowed. A run records such a refusal
    on the document (``understand._set_aside``); the route now does the same."""
    Unreadable.calls = Unreadable.closed = 0
    client = serve(hosted_config(), llm_factory=Unreadable)
    karin = join(client, KARIN)
    doc = upload(karin, "inskannad.pdf", PDF).json()
    original = client.app.state.workspaces.uploads_dir(karin.workspace_id) / doc["sha256"]

    refused = karin.post(f"/api/documents/{doc['id']}/transcribe")
    assert (refused.status_code, refused.json()["code"]) == (415, "document_refused"), refused.text
    assert "text recognition" in refused.json()["detail"]
    stored = next(d for d in karin.get("/api/documents").json() if d["id"] == doc["id"])
    assert stored["status"] == "failed" and any("text recognition" in w for w in stored["warnings"])
    assert not original.exists(), "nothing can be read from it a second time either"

    again = karin.post(f"/api/documents/{doc['id']}/transcribe")
    assert again.status_code == 409 and Unreadable.calls == 1, "the same doomed call is not paid for twice"
    assert "could not be read" in again.json()["detail"]
    # the client that holds the key is closed even when the call it was handed over for was refused
    assert Unreadable.closed == 1


# What a provider fault reads as, from the SDK and from the model seam. The key is the operator's: a client can mend
# none of it, and is not told to.
_PROVIDER_FAULTS = [
    ("RateLimitError: Error code: 429 - insufficient_quota", "internal", "no_credit"),
    ("OpenAI rejected the API key (401).", "internal", "invalid_key"),
    ("no usable strong model for seam product.model: NotFoundError 404", "internal", "model_blocked"),
]


@pytest.mark.parametrize(("stored", "code", "theirs"), _PROVIDER_FAULTS, ids=["quota", "key", "no-model"])
def test_a_hosted_client_is_never_told_to_fix_the_operators_provider_account(serve, monkeypatch, caplog, stored: str,
                                                                             code: str, theirs: str):
    from phiuto import engine as engine_module
    from phiuto.keycheck import OPERATORS_FAULT
    from phiuto.llm import LLMFatal

    async def derive(*_args):
        raise LLMFatal(stored)
    monkeypatch.setattr(engine_module, "derive_product_model", derive)
    karin = join(serve(hosted_config()), KARIN)
    run_id = karin.run_to("failed")

    run = karin.get(f"/api/runs/{run_id}").json()
    assert (run["error"], run["error_help"]) == (OPERATORS_FAULT, {"code": code, "message": OPERATORS_FAULT})
    feed = karin.get(f"/api/runs/{run_id}/events").text
    assert OPERATORS_FAULT in feed and stored not in feed and "OpenAI" not in feed
    assert f"model-service fault: {theirs}" in caplog.text, "the operator still reads which fault it is"
    download = karin.get("/api/workspace/export")
    assert download.json()["runs"][0]["error"] == OPERATORS_FAULT and stored not in download.text


def test_a_hosted_client_reading_a_pdf_is_not_told_the_operators_key_is_at_fault(serve, caplog):
    from phiuto.keycheck import OPERATORS_FAULT
    from phiuto.llm import LLMFatal

    class Refused(Unreadable):
        async def structured(self, *args, **kwargs):
            raise LLMFatal("OpenAI rejected the API key (401).")

    karin = join(serve(hosted_config(), llm_factory=Refused), KARIN)
    doc = upload(karin, "nordlys-one-pager.pdf", PDF).json()
    answer = karin.post(f"/api/documents/{doc['id']}/transcribe")
    assert (answer.status_code, answer.json()["code"], answer.json()["detail"]) == (502, "internal", OPERATORS_FAULT)
    assert "model-service fault: invalid_key" in caplog.text


def test_reading_documents_is_bounded_like_runs_so_one_tenant_cannot_fill_the_container(serve):
    """A transcription holds a whole PDF, its base64 copy and the answer in memory. It was the one
    shared model route with no bound at all: a tenant with forty PDFs could start forty at once."""
    client = serve(hosted_config(max_runs_global=2), llm_factory=Unreadable)
    karin = join(client, KARIN)
    doc = upload(karin, "nordlys-one-pager.pdf", PDF).json()
    client.app.state.transcribing.update({"annan-ws/aaaaaaaaaaaa", "annan-ws/bbbbbbbbbbbb"})
    busy = karin.post(f"/api/documents/{doc['id']}/transcribe")
    assert (busy.status_code, busy.json()["code"]) == (429, "transcribing_busy"), busy.text
    assert busy.headers["retry-after"] == "30"
    client.app.state.transcribing.clear()
    assert karin.post(f"/api/documents/{doc['id']}/transcribe").status_code in (200, 415), "the bound is not a latch"


# ── the workspace ────────────────────────────────────────────────────────────


def test_the_workspace_can_be_read_changed_exported_and_deleted(client):
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    ws_id = karin.workspace_id
    patched = karin.patch("/api/workspace", json={"name": "Nordlys Sverige AB", "website": SITE,
                                                  "profile": {"budget_eur": 900.0, "max_minutes": 600, "geographies": ["SE"]}})
    assert patched.status_code == 200
    assert (patched.json()["name"], patched.json()["website"]) == ("Nordlys Sverige AB", f"https://{SITE}/")
    assert patched.json()["profile"] == {"budget_eur": 25.0, "geographies": ["SE"], "max_minutes": 45.0}
    assert karin.get("/api/session").json()["workspace"]["profile"]["budget_eur"] == 25.0
    assert karin.patch("/api/workspace", json={"website": "not a website"}).status_code == 400
    assert karin.patch("/api/workspace", json={"profile": {"budget_eur": "lots"}}).status_code == 422

    upload(karin, "kunder.csv", build.customer_csv(), "customers")
    run_id = karin.run_to("done", options={"n_leads": 3})
    exported = karin.get("/api/workspace/export")
    assert exported.headers["content-disposition"] == f'attachment; filename="phiuto-workspace-{ws_id}.json"'
    body = exported.json()
    assert body["workspace"]["id"] == ws_id and body["user"] == {"email": KARIN}
    assert [r["id"] for r in body["runs"]] == [run_id] and body["runs"][0]["events"] and len(body["documents"]) == 1
    assert "payloads" not in body and "pw_hash" not in exported.text

    ws_dir = client.app.state.workspaces.dir_for(ws_id)
    wrong = karin.delete("/api/workspace", json={"password": "not the password"})
    assert (wrong.status_code, wrong.json()["code"]) == (403, "wrong_password") and ws_dir.is_dir()
    gone = karin.delete("/api/workspace", json={"password": PASSWORD})
    assert gone.json() == {"ok": True} and 'phiuto_session=""' in gone.headers["set-cookie"]
    assert not ws_dir.exists() and client.app.state.control.get_workspace(ws_id) is None
    assert karin.get("/api/runs").status_code == 401
    assert Tenant(client).post("/api/auth/login", json={"email": KARIN, "password": PASSWORD}).status_code == 401
    assert client.app.state.control.recent_audit(ws_id)[0]["action"] == "workspace.deleted"     # the record stays
    assert sven.get("/api/workspace").json()["name"] == "Dalarna Mekan AB", "the neighbour is untouched"


# ── starting and reviewing a run ─────────────────────────────────────────────


@pytest.mark.parametrize("brief", [
    "Find candidates to hire for our sales team", "We need job seekers in Gothenburg", "Please recruit for us",
    "Find candidates to hire", "Headhunt senior engineers", "Hitta kandidater att anställa åt oss",
    "Lista arbetssökande ingenjörer", "Rekrytera åt oss i Västerås", "headhunta en ny VD"])
def test_a_brief_that_asks_for_people_to_hire_is_refused(brief):
    assert recruiting_refusal(brief) and "does not look for people to hire" in recruiting_refusal(brief)


@pytest.mark.parametrize("brief", [
    "", "We sell recruiting software to HR managers at manufacturers", "Our buyers are headhunting firms and staffing agencies",
    "Vi säljer rekryteringssystem till HR-chefer", "Companies that are hiring sustainability staff are a good sign",
    "Talent management suites for the public sector", "Talent-sourcing software in the Nordics",
    "Talent Sourcing Manager"])
def test_selling_to_hr_is_an_ordinary_goal(brief):
    assert recruiting_refusal(brief) is None


@pytest.mark.parametrize("offer", [
    "Applicant tracking software that helps teams find candidates",
    "A job board that connects employers with job seekers", "We headhunt and source candidates for manufacturers",
    "Vi hjälper företag att hitta kandidater"])
def test_an_offer_says_what_is_sold_and_is_held_only_to_requests_for_people_to_hire(offer):
    assert recruiting_refusal(offers=[offer]) is None
    assert recruiting_refusal(offer), "the same words as a brief or a role still ask for people"


@pytest.mark.parametrize("offer", [
    "Find candidates to hire", "We have people to hire", "Recruit for us", "Hire for us",
    "Kandidater att rekrytera", "Rekrytera till oss"])
def test_an_offer_that_asks_phiuto_to_recruit_is_refused(offer):
    assert recruiting_refusal(offers=["ESG software", offer]) and recruiting_refusal(offer)


def test_the_acceptable_use_refusal_is_a_400_and_starts_nothing(client):
    karin = join(client, KARIN)
    refused = karin.post("/api/runs", json={"website": SITE, "options": {"brief": "Find job-seekers we can hire"}})
    assert (refused.status_code, refused.json()["code"]) == (400, "acceptable_use")
    assert karin.get("/api/runs").json() == []
    assert karin.post("/api/runs", json={"website": "ftp://nordlys.example"}).status_code == 400


def test_the_acceptable_use_rule_holds_for_the_personas_and_for_what_an_approval_says(client):
    """The brief was refused at the start, and the same words were taken as job titles, or at the review pause."""
    karin = join(client, KARIN)
    asked = karin.post("/api/runs", json={"website": SITE, "options": {"persona_titles": ["CFO", "Job seekers"]}})
    assert (asked.status_code, asked.json()["code"]) == (400, "acceptable_use") and karin.get("/api/runs").json() == []

    run_id = karin.run_to("awaiting_user", options={**PARKED, "persona_titles": ["Talent Sourcing Manager"]})
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    before = store.get_run(run_id)
    shown = karin.get(f"/api/runs/{run_id}").json()
    model, playbook = shown["model"], shown["strategy"]
    offer = {**model, "offer": {**model["offer"], "value": "We find candidates to hire"}}
    group = {**model, "buying_group": [{"function": "Talent", "titles": ["job seekers"]}]}
    segment = {**playbook["segments"][0], "buying_group": [{"function": "Talent", "titles": ["Job-seekers"]}]}
    for edit in ({"options": {"brief": "Find candidates to hire"}}, {"options": {"persona_titles": ["job seekers"]}},
                 {"model": offer}, {"model": group},
                 {"strategy": {**playbook, "segments": [segment, *playbook["segments"][1:]]}}):
        refused = karin.post(f"/api/runs/{run_id}/approve",
                             json={"stage": "model", "review_token": shown["review_token"], **edit})
        assert (refused.status_code, refused.json()["code"]) == (400, "acceptable_use"), (list(edit), refused.text)
    after = store.get_run(run_id)
    assert (after["status"], after["options"], after["model"], after["strategy"]) == \
        ("awaiting_user", before["options"], before["model"], before["strategy"]), "nothing saved, nothing released"

    # what the engine read is not the client's brief: the page posts the whole model back with the one edit made
    store.update_run(run_id, model_json={**model, "offer": {**model["offer"], "value": "We find candidates to hire"}})
    shown = karin.get(f"/api/runs/{run_id}").json()
    approved = karin.post(f"/api/runs/{run_id}/approve",
                          json={"stage": "model", "review_token": shown["review_token"],
                                "model": {**shown["model"], "tone": "plain"}})
    assert approved.json() == {"ok": True}
    ws_id = karin.workspace_id
    client.portal.call(lambda: client.app.state.runs.cancel(ws_id, run_id))


@pytest.mark.parametrize("offer", ["Applicant tracking software that helps teams find candidates",
                                   "A job board that connects employers with job seekers"])
def test_an_approval_takes_an_offer_that_sells_recruiting_tools_and_a_title_that_buys_them(client, offer):
    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options=PARKED)
    shown = karin.get(f"/api/runs/{run_id}").json()
    model = shown["model"]
    edited = {**model, "offer": {**model["offer"], "value": offer},
              "buying_group": [{"function": "Talent", "titles": ["Talent Sourcing Manager"]}]}
    approved = karin.post(f"/api/runs/{run_id}/approve",
                          json={"stage": "model", "review_token": shown["review_token"], "model": edited})
    assert approved.json() == {"ok": True}, approved.text
    ws_id = karin.workspace_id
    client.portal.call(lambda: client.app.state.runs.cancel(ws_id, run_id))


def test_a_run_starts_with_no_key_header(client):
    karin = join(client, KARIN)
    started = karin.post("/api/runs", json={"website": "https://nordlys.example/"})
    assert started.status_code == 200 and started.json()["run_id"]


def test_uploaded_lists_are_merged_into_the_run_and_the_run_names_its_documents(client):
    karin = join(client, KARIN)
    targets = upload(karin, "mål.txt", "Hallsta Verkstad AB\nostgota-gjuteri.example\n".encode(), "targets").json()
    avoid = upload(karin, "nej.csv", "Company\nVärmland Stål AB\n".encode(), "exclusions").json()
    unknown = karin.post("/api/runs", json={"website": SITE, "document_ids": [targets["id"], "f" * 12]})
    assert unknown.status_code == 404 and karin.get("/api/runs").json() == []

    run_id = karin.run_to("awaiting_user", options={"n_leads": 3, "review": True, "exclusions": ["värmland stål ab", "Own AB"]},
                          strategy="lite", refresh=True)
    run = karin.get(f"/api/runs/{run_id}").json()
    assert run["options"]["target_list"] == ["Hallsta Verkstad AB", "ostgota-gjuteri.example"]
    assert run["options"]["exclusions"] == ["värmland stål ab", "Own AB"], "no duplicate; the client's spelling first"
    assert run["extras"] == {"document_ids": [targets["id"], avoid["id"]], "strategy": "lite", "refresh": True,
                             "user_id": run["extras"]["user_id"], "workspace_id": karin.workspace_id}
    assert [d["id"] for d in run["documents"]] == [targets["id"], avoid["id"]] and "text" not in run["documents"][0]
    assert karin.post(f"/api/runs/{run_id}/cancel").json() == {"ok": True}


def test_a_review_is_validated_before_the_run_is_released(client):
    from phiuto.strategy import GtmStrategy

    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options={"n_leads": 3, "review": True})
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    parked = lambda: karin.get(f"/api/runs/{run_id}").json()            # noqa: E731
    assert parked()["stage"] == "model"

    secret = "CANARY" + "x7" * 12
    for body, field in (({"strategy": {"mode": "deck", "summary": secret}}, "body.strategy.mode"),
                        ({"options": {"n_leads": secret}}, "body.options.n_leads"),
                        ({"model": {"seller_name": {"nested": secret}}}, "body.model.")):
        refused = karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model", **body})
        assert refused.status_code == 422 and secret not in refused.text, refused.text
        assert any(err["field"].startswith(field) for err in refused.json()["errors"]), refused.json()
        assert parked()["status"] == "awaiting_user", "a refusal releases nothing"
        assert store.latest_strategy(status="approved") is None, "and saves nothing"

    shown = parked()
    for lo, hi in ((500, 10), (-1, None)):
        edited = {**shown["model"], "icp": {**shown["model"]["icp"], "size_min": lo, "size_max": hi}}
        refused = karin.post(f"/api/runs/{run_id}/approve",
                             json={"stage": "model", "model": edited, "review_token": shown["review_token"]})
        assert refused.status_code == 422 and "employees" in refused.json()["detail"], refused.text
        assert parked()["status"] == "awaiting_user" and store.latest_seller_model(status="approved") is None

    # the playbook the engine drafted for this pause, with the seller's own edit — or, for an engine
    # that drafts none, one written from scratch: the route's contract is the same either way
    shown = parked()
    draft = shown["strategy"] or GtmStrategy(mode="lite", content_key="ck-nordlys").model_dump(mode="json")
    playbook = {**draft, "summary": "Mid-sized manufacturers in Sweden that report under CSRD."}
    assert karin.post(f"/api/runs/{'0' * 12}/approve", json={"stage": "model", "strategy": playbook}).status_code == 404
    assert store.latest_strategy(status="approved") is None
    approved = karin.post(f"/api/runs/{run_id}/approve",
                          json={"stage": "model", "strategy": playbook, "review_token": shown["review_token"]})
    assert approved.json() == {"ok": True}
    saved = store.latest_strategy(status="approved")
    assert saved["summary"] == playbook["summary"] and saved["content_key"] == draft["content_key"]
    assert saved["version"] == (store.latest_strategy(status="draft") or {"version": 0})["version"] + 1, "a NEW version"
    latest = karin.get("/api/strategy").json()
    assert (latest["version"], latest["status"], latest["summary"]) == (saved["version"], "approved", playbook["summary"])
    assert store.get_run(run_id)["strategy"]["summary"] == playbook["summary"]
    # the run's own copy says which version it now is — the run's Playbook tab, its export and
    # GET /api/strategy must agree (seen in the browser: the run kept saying "Version 1")
    assert store.get_run(run_id)["strategy"]["version"] == saved["version"]

    wait_until(lambda: (store.get_run(run_id)["status"], store.get_run(run_id)["stage"]) == ("awaiting_user", "plan"))
    assert karin.post(f"/api/runs/{run_id}/approve", json={"stage": "plan", "options": {"n_leads": 5000}}).json() == {"ok": True}
    await_status(client, run_id, "done", karin.workspace_id)
    assert parked()["goal"]["n_leads"] <= 50, "an approval is not a way around the clamps"
    assert karin.post(f"/api/runs/{run_id}/approve", json={"stage": "plan"}).json() == {"ok": False}
    assert karin.get(f"/api/runs/{run_id}/events").text.rstrip().endswith('data: {"status": "done"}')

    exported = karin.get("/api/strategy/export.md")
    assert exported.status_code == 200 and exported.headers["content-type"].startswith("text/markdown")
    assert exported.text.startswith("# Go-to-market playbook") and "attachment" in exported.headers["content-disposition"]
    assert [row["action"] for row in client.app.state.control.recent_audit(karin.workspace_id)].count("strategy.approved") == 1


def test_an_approval_the_supervisor_refuses_saves_no_playbook_version(client, monkeypatch):
    """The UI says "Nothing was saved and the run is still waiting" on a 422 — so every refusal must
    come before the approved version is written."""
    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options={"n_leads": 3, "review": True})
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    shown = karin.get(f"/api/runs/{run_id}").json()
    draft = shown["strategy"]
    if draft is None:
        from phiuto.strategy import GtmStrategy
        draft = GtmStrategy(mode="lite", content_key="ck-nordlys").model_dump(mode="json")

    def refuse(edits):
        raise ValueError("These run options are not valid: n_leads.")
    monkeypatch.setattr(client.app.state.runs, "bounded_edits", refuse)
    refused = karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model", "strategy": {**draft, "summary": "x"},
                                                               "review_token": shown["review_token"]})
    assert refused.status_code == 422 and store.latest_strategy(status="approved") is None
    assert store.get_run(run_id)["status"] == "awaiting_user"


def test_the_terms_a_client_accepts_are_linked_when_the_operator_publishes_them(serve):
    from phiuto.hosting import HostingConfigError, load_hosting

    plain = serve(hosted_config()).get("/api/session").json()
    assert (plain["processor_terms_url"], plain["privacy_notice_url"]) == ("", "")
    linked = serve(hosted_config(terms_url="https://phiuto.example/terms",
                                 privacy_url="https://phiuto.example/privacy")).get("/api/session").json()
    assert (linked["processor_terms_url"], linked["privacy_notice_url"]) == (
        "https://phiuto.example/terms", "https://phiuto.example/privacy")
    env = {"PHIUTO_MODE": "hosted", "PHIUTO_PUBLIC_URL": "https://app.phiuto.example", "PHIUTO_SECRET": "d" * 40,
           "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy", "OPENAI_API_KEY": canary_key(),
           "PHIUTO_CHROMIUM_SANDBOX": "1"}          # an internet-facing server says how Chromium runs (B1c REVISION 6)
    assert load_hosting({**env, "PHIUTO_TERMS_URL": "https://phiuto.example/terms"}).terms_url.endswith("/terms")
    with pytest.raises(HostingConfigError, match="PHIUTO_PRIVACY_URL must be an https"):
        load_hosting({**env, "PHIUTO_TERMS_URL": "https://phiuto.example/terms", "PHIUTO_PRIVACY_URL": "javascript:alert(1)"})
    with pytest.raises(HostingConfigError, match="PHIUTO_TERMS_URL is required"):
        load_hosting(env)                   # a live server does not boot with terms nobody can open


def test_a_hosted_server_refuses_to_boot_on_a_key_the_provider_rejects(settings, tmp_path):
    import dataclasses

    from phiuto.server import create_app
    from phiuto.hosting import load_hosting
    import httpx
    from starlette.testclient import TestClient

    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Incorrect API key provided", "code": "invalid_api_key"}})

    # offline=False so the boot check runs; nothing else in the lifespan touches the network before it
    app = create_app(dataclasses.replace(settings, offline=False, openai_api_key=canary_key()), hosted_config())
    app.state.key_check_client = httpx.AsyncClient(transport=httpx.MockTransport(refuse))
    with pytest.raises(RuntimeError, match="invalid_key"):      # the report's code is in the message
        with TestClient(app):
            pass


def test_offline_fixtures_skip_the_boot_key_check(serve):
    client = serve(hosted_config())          # conftest serves offline fixtures: no provider is reachable
    assert client.get("/api/session").status_code == 200


def test_the_erase_card_does_not_tell_the_seller_an_incomplete_erasure_finished(client):
    """``Workspaces.erase_person`` reports ``searches_going`` precisely so that nobody is told an
    erasure finished when a search of another process may still write the name back — and
    ``/api/erase`` hands that report straight to the browser, which must not print "Erased." then."""
    served = client.get("/ui/run.js")
    assert served.status_code == 200
    card = served.text.split("function eraseCard()", 1)[1].split("\n/*", 1)[0]
    assert "r.searches_going" in card and "Not finished: a search started outside this server" in card


def test_the_ui_files_are_revalidated_so_an_update_reaches_every_browser(client):
    answered = client.get("/ui/app.js")
    assert answered.status_code == 200 and answered.headers["cache-control"] == "no-cache"
    assert answered.headers.get("etag"), "no-cache is cheap only because the file carries an ETag"
    assert client.get("/api/session").headers["cache-control"] == "no-store"


def test_a_pdf_cannot_be_turned_into_a_list_and_is_told_the_rule_that_applies(client):
    karin = join(client, KARIN)
    doc = upload(karin, "kunder.pdf", PDF).json()
    refused = karin.patch(f"/api/documents/{doc['id']}", json={"kind": "customers"})
    assert refused.status_code == 409 and "Upload a list as CSV or XLSX" in refused.json()["detail"]
    assert "upload it again as customers" not in refused.json()["detail"], "advice that would only be refused next"


def test_a_workspace_without_a_playbook_says_so(client):
    karin = join(client, KARIN)
    assert karin.get("/api/strategy").status_code == 404 and karin.get("/api/strategy/export.md").status_code == 404


def test_a_run_the_supervisor_refuses_with_a_value_error_is_a_400_and_starts_nothing(client, monkeypatch):
    """``Runs.start`` raises ``ValueError`` before any row exists (extras that are not plain JSON, an
    id that is not one); the client gets the sentence as a 400, never a 500 with a traceback behind it."""
    karin = join(client, KARIN)

    def refuse(*_args, **_kwargs):
        raise ValueError("A run's extras must be plain JSON values: text, numbers, true/false, lists and objects.")

    monkeypatch.setattr(client.app.state.runs, "start", refuse)
    answer = karin.post("/api/runs", json={"website": SITE})
    assert (answer.status_code, answer.json()["code"]) == (400, "bad_run"), answer.text
    assert answer.json()["detail"].startswith("A run's extras must be plain JSON")
    assert karin.get("/api/runs").json() == [] and client.app.state.runs.active() == 0


def test_a_hosted_run_identifies_itself_as_the_operator_named_it_or_else_as_phiuto(serve, tmp_path):
    """Spec §4 makes the hosted User-Agent ``Phiuto/<version> (+<contact>; respects robots.txt)`` — but
    an operator who set ``PHIUTO_USER_AGENT`` (``get_settings`` puts it on the base ``Settings``) has
    named their deployment, and that name is what their runs carry. Only the demo default is replaced."""
    import dataclasses

    from phiuto import __version__, tenancy
    from phiuto.engine import Engine
    from phiuto.hosting import Hosting

    hosting, ws_dir = hosted_config(), tmp_path / "ws" / ("a" * 12)
    stock = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0)
    product = tenancy.run_settings(stock, hosting, ws_dir).user_agent
    assert product == f"Phiuto/{__version__} (+https://phiuto.example/bot; respects robots.txt)" and "Demo" not in product
    own = "AcmeProspecting/2.0 (+https://acme.example/bot; respects robots.txt)"
    named = dataclasses.replace(stock, user_agent=own)
    assert tenancy.run_settings(named, hosting, ws_dir).user_agent == own
    assert tenancy.hosted_user_agent(named, hosting) == own and tenancy.hosted_user_agent(stock, hosting) == product
    # local mode never rewrites it, whichever it is
    assert tenancy.run_settings(named, Hosting(), ws_dir).user_agent == own
    assert tenancy.run_settings(stock, Hosting(), ws_dir).user_agent == stock.user_agent

    # and through the API: the Settings a hosted run is built with carry the operator's string
    held: list[Settings] = []

    def spy(per_run: Settings, store) -> Engine:
        held.append(per_run)
        return Engine(per_run, store)

    client = serve(hosting, settings_=named, engine_factory=spy)
    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options={"n_leads": 3, "review": True})
    assert [s.user_agent for s in held] == [own] and held[0].stealth is False
    assert karin.post(f"/api/runs/{run_id}/cancel").json() == {"ok": True}


def test_the_client_address_header_opt_in_is_read_from_the_environment(monkeypatch, settings):
    """``PHIUTO_CLIENT_IP_HEADER=<name>`` is the ONLY way a platform's address header is trusted (spec
    §5.2); unset, no such header is read — whatever a request claims. Read once, by ``load_hosting`` (B1d, audit
    boot-01: public mode refuses it there), and the app takes it from the ``Hosting`` it is given."""
    import phiuto.hosting as hosting_module
    import phiuto.server as server

    env = {"PHIUTO_MODE": "hosted", "PHIUTO_PUBLIC_URL": BASE_URL, "PHIUTO_SECRET": service_secret(),
           "PHIUTO_OFFLINE": "1", "OPENAI_API_KEY": canary_key(), "PHIUTO_CLIENT_IP_HEADER": " Fly-Client-IP "}
    monkeypatch.setattr(hosting_module, "load_env", lambda: dict(env))
    assert server.create_app(settings).state.client_ip_header == "Fly-Client-IP"
    local = {"PHIUTO_CLIENT_IP_HEADER": " Fly-Client-IP "}
    monkeypatch.setattr(hosting_module, "load_env", lambda: dict(local))
    assert server.create_app(settings).state.client_ip_header == "Fly-Client-IP", "local mode reads it the same way"
    env.pop("PHIUTO_CLIENT_IP_HEADER")
    monkeypatch.setattr(hosting_module, "load_env", lambda: dict(env))
    assert server.create_app(settings).state.client_ip_header == ""


# ── rate limits, on an injected clock ────────────────────────────────────────


def login(client, email: str, password: str, **headers: str):
    return Tenant(client).post("/api/auth/login", json={"email": email, "password": password}, headers=headers)


def test_sign_in_is_limited_per_address_and_says_when_to_come_back(serve):
    clock = FakeClock()
    client = serve(hosted_config(), limiter=RateLimiter(clock=clock))
    join(client, KARIN)
    assert [login(client, f"nobody{i}@nordlys.example", "wrong password").status_code for i in range(6)] == [401] * 5 + [429]
    limited = login(client, KARIN, PASSWORD)
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) >= 1
    assert limited.json()["code"] == "rate_limited" and "Try again in" in limited.json()["detail"]
    clock.advance(60)
    assert login(client, KARIN, PASSWORD).status_code == 200


def test_only_failed_attempts_count_against_an_address_and_a_neighbour_cannot_lock_it_out(serve):
    clock = FakeClock()
    client = serve(hosted_config(), limiter=RateLimiter(clock=clock), client_ip_header="Fly-Client-IP")
    join(client, KARIN)
    home, elsewhere = {"Fly-Client-IP": "2001:db8:0:1::10"}, {"Fly-Client-IP": "198.51.100.7"}
    for _ in range(14):                                     # signing in successfully, all day, costs nothing
        assert login(client, KARIN, PASSWORD, **home).status_code == 200
        clock.advance(30)
    statuses = []
    for _ in range(11):                                     # someone elsewhere guesses at her password
        statuses.append(login(client, KARIN, "a wrong guess", **elsewhere).status_code)
        clock.advance(15)
    assert statuses == [401] * 10 + [429], "ten failed guesses an hour from one network"
    assert login(client, KARIN, PASSWORD, **elsewhere).status_code == 429, "that network is out of guesses, right or wrong"
    assert login(client, KARIN, PASSWORD, **home).status_code == 200, "and she is not locked out from her own"
    # the same /64 is one client, however many addresses it rotates through
    assert login(client, KARIN, "a wrong guess", **{"Fly-Client-IP": "198.51.100.8"}).status_code == 401
    rotating = [login(client, "x@nordlys.example", "wrong guess", **{"Fly-Client-IP": f"2001:db8:0:9::{i}"}).status_code
                for i in range(1, 7)]
    assert rotating == [401] * 5 + [429]


def test_the_client_address_header_is_trusted_only_when_the_operator_opted_in(serve):
    client = serve(hosted_config(), limiter=RateLimiter(clock=FakeClock()))
    codes = [login(client, "x@nordlys.example", "wrong guess", **{"Fly-Client-IP": f"198.51.100.{i}",
                                                                   "X-Forwarded-For": f"203.0.113.{i}"}).status_code
             for i in range(1, 7)]
    assert codes == [401] * 5 + [429], "a header anyone can send does not buy a fresh allowance"


def test_every_address_has_a_general_allowance_and_the_health_check_is_outside_it(serve):
    clock = FakeClock()
    client = serve(hosted_config(), limiter=RateLimiter(clock=clock))
    statuses = {client.get("/api/health").status_code for _ in range(300)}
    assert statuses == {200}
    limited = client.get("/api/health")
    assert limited.status_code == 429 and limited.headers["retry-after"] == "1" and SECURITY_HEADERS <= set(limited.headers)
    assert client.get("/healthz").status_code == 200
    clock.advance(60)
    assert client.get("/api/health").status_code == 200


def test_transcriptions_uploads_erasures_and_run_starts_have_their_own_limits(serve, tmp_path):
    # transcription is the one remaining key-bearing, money-spending call — on a client of its own data
    # dir (a fresh control plane, so KARIN can join it too below) — so the documents it uploads to reach
    # the rate limit do not eat into the upload allowance asserted below
    limited = serve(hosted_config(), settings_=Settings(offline=True, data_dir=tmp_path / "transcribe"),
                    limiter=RateLimiter(clock=FakeClock()))
    karin_t, sven_t = join(limited, KARIN), join(limited, SVEN, "Dalarna Mekan AB")
    mine = upload(karin_t, "a.txt", b"Bolag AB").json()
    assert [karin_t.post(f"/api/documents/{mine['id']}/transcribe").status_code
            for _ in range(11)] == [409] * 10 + [429]
    theirs = upload(sven_t, "b.txt", b"Bolag AB").json()
    assert sven_t.post(f"/api/documents/{theirs['id']}/transcribe").status_code == 409, \
        "a limit per workspace is not a limit on the neighbour"

    client = serve(hosted_config(max_documents=100), limiter=RateLimiter(clock=FakeClock()))
    karin = join(client, KARIN)
    assert [karin.post("/api/erase", json={"name": f"Ingen Alls{letter}", "domain": "ingen.example"}).status_code
            for letter in "abcdefg"] == [200] * 6 + [429]
    assert [upload(karin, f"{i}.txt", f"Bolag {i} AB".encode()).status_code for i in range(31)] == [201] * 30 + [429]
    starts = [karin.post("/api/runs", json={"website": "not a website"}).status_code for _ in range(7)]
    assert starts == [400] * 6 + [429]
    visitor = Tenant(client)
    assert [visitor.post("/api/auth/reset", json={"token": "made-up", "password": PASSWORD}).status_code
            for _ in range(6)] == [400] * 5 + [429]


# ── the guards ───────────────────────────────────────────────────────────────


def test_security_headers_are_on_every_answer_success_refusal_and_crash(client, monkeypatch):
    karin = join(client, KARIN)
    answers = {
        200: karin.get("/api/runs"), 401: client.get("/api/runs"), 404: karin.get(f"/api/runs/{'0' * 12}"),
        403: client.post("/api/runs", json={}), 421: client.get("/api/health", headers={"Host": "evil.example"}),
        422: karin.post("/api/runs", json={"website": 7}), 405: karin.put("/api/runs"),
        413: karin.post("/api/runs", content=b"x" * (MAX_JSON_BODY + 1)),
    }
    monkeypatch.setattr(client.app.state.workspaces, "store_for", lambda ws_id: 1 / 0)
    answers[500] = karin.get("/api/runs")
    for status, answer in answers.items():
        assert answer.status_code == status, (status, answer.text)
        assert SECURITY_HEADERS <= set(answer.headers), status
        assert answer.headers["cache-control"] == "no-store" and answer.headers["x-content-type-options"] == "nosniff"
        assert answer.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
        if status >= 400:
            assert isinstance(answer.json()["detail"], str) and "code" in answer.json(), status
    assert "Traceback" not in answers[500].text and "ZeroDivisionError" not in answers[500].text
    for path in ("/", "/ui/app.js", "/healthz"):
        assert SECURITY_HEADERS <= set(client.get(path).headers), path
    assert client.get("/ui/app.js").headers.get("cache-control") != "no-store", "only /api/* is never cached"


def test_only_the_public_host_is_answered(serve):
    client = serve(hosted_config(public_url=BASE_URL, allowed_hosts=("127.0.0.1", "app.phiuto.example")))
    for host in ("evil.example", "localhost:8000", "app.phiuto.example.evil.example"):
        assert client.get("/api/session", headers={"Host": host}).status_code == 421, host
    for host in ("127.0.0.1:8000", "app.phiuto.example", "APP.PHIUTO.EXAMPLE:443"):
        assert client.get("/api/session", headers={"Host": host}).status_code == 200, host
    assert client.get("/healthz", headers={"Host": "10.0.0.7"}).json() == {"ok": True}


@pytest.mark.parametrize("headers, status", [
    ({}, 403), ({"X-Phiuto-Request": "0"}, 403), ({"X-Phiuto-Request": "1"}, 200),
    ({"X-Phiuto-Request": "1", "Origin": BASE_URL}, 200), ({"X-Phiuto-Request": "1", "Origin": "https://evil.example"}, 403),
    ({"X-Phiuto-Request": "1", "Origin": "http://127.0.0.1:9000"}, 403), ({"X-Phiuto-Request": "1", "Origin": "null"}, 403),
    ({"X-Phiuto-Request": "1", "Origin": "http://[::1"}, 403),
    ({"X-Phiuto-Request": "1", "Sec-Fetch-Site": "same-origin"}, 200), ({"X-Phiuto-Request": "1", "Sec-Fetch-Site": "none"}, 200),
    ({"X-Phiuto-Request": "1", "Sec-Fetch-Site": "cross-site"}, 403),
    ({"X-Phiuto-Request": "1", "Sec-Fetch-Site": "same-site"}, 403),
])
def test_the_csrf_matrix(client, headers, status):
    for method, path in (("POST", "/api/auth/logout"), ("PATCH", "/api/workspace"), ("DELETE", "/api/documents/" + "0" * 12),
                         ("PUT", "/api/documents?name=a.txt")):
        answer = client.request(method, path, headers=headers, json={})
        refused = answer.status_code == 403 and answer.json()["code"] == "csrf_refused"
        assert refused == (status == 403), (method, path, answer.status_code)
    assert client.get("/api/session", headers={k: v for k, v in headers.items() if k != "X-Phiuto-Request"}).status_code == 200


def test_a_validation_error_names_fields_and_never_repeats_what_was_sent(client):
    karin, secret = join(client, KARIN), "CANARY-" + "s3cr3t" * 6
    attempts = [
        karin.post("/api/runs", json={"website": [secret], "options": {"n_leads": secret, secret: 1}, "strategy": secret}),
        karin.post("/api/auth/signup", json={"email": {"a": secret}, "password": [secret], "accept_terms": secret}),
        karin.post("/api/erase", json={"name": secret * 60, "domain": 5}),
        karin.post("/api/runs", content=('{"website": "' + secret + '", ').encode(),
                   headers={"Content-Type": "application/json"}),
        karin.put("/api/documents", params={"name": "a.txt", "kind": secret}, content=b"x"),
        karin.get(f"/api/runs/{'0' * 12}/events", params={"after": secret}),
        karin.patch("/api/workspace", json={"profile": {"geographies": {secret: secret}}}),
        # a dict KEY is the client's text too — even one shaped like a field name
        karin.post("/api/runs", json={"website": SITE, "options": {"geographies": {"CANARY_s3cr3t_key": 1}}}),
        karin.post(f"/api/runs/{'0' * 12}/approve", json={"stage": {"CANARY_s3cr3t_key": secret}}),
    ]
    for answer in attempts:
        assert answer.status_code == 422, answer.text
        assert secret not in answer.text and "s3cr3t" not in answer.text, answer.text
        body = answer.json()
        assert body["code"] == "validation" and body["errors"] and set(body["errors"][0]) == {"field", "message"}
    assert attempts[0].json()["errors"][0]["field"] == "body.website"
    # the rule itself: a path part that is no field of ours is the client's text; a validator's own words are not trusted
    from phiuto.server import _field_errors

    shown = _field_errors([{"loc": ("body", "options", "CANARY_s3cr3t_key", 3, "n_leads"), "type": "int_parsing",
                            "msg": "Input should be a valid integer", "input": secret, "ctx": {"error": secret}},
                           {"loc": ("body", "website"), "msg": f"Value error, bad value {secret}", "type": "value_error"}])
    assert shown == [{"field": "body.options.….3.n_leads", "message": "Input should be a valid integer"},
                     {"field": "body.website", "message": "This value is not valid."}]


def test_a_json_body_over_a_megabyte_is_refused_declared_or_not(client):
    karin = join(client, KARIN)
    declared = karin.post("/api/runs", content=b'{"website": "' + b"x" * MAX_JSON_BODY + b'"}',
                          headers={"Content-Type": "application/json"})
    assert (declared.status_code, declared.json()["code"]) == (413, "body_too_large")

    def chunks():
        yield b'{"website": "'
        for _ in range(40):
            yield b"x" * (64 * 1024)
        yield b'"}'

    streamed = karin.post("/api/runs", content=chunks(), headers={"Content-Type": "application/json"})
    assert (streamed.status_code, streamed.json()["code"]) == (413, "body_too_large")
    assert karin.get("/api/runs").json() == []


# ── the small pieces under the routes (additive to auth.py and keycheck.py) ──


def test_a_refund_gives_back_exactly_the_token_a_successful_attempt_spent():
    clock = FakeClock()
    limiter, limit = RateLimiter(clock=clock), {"limit": 3, "per_seconds": 3600.0}
    hers, other = "karin@nordlys.example|198.51.100.7", "someone@else.example|198.51.100.7"

    def spend(key: str, times: int) -> list[bool]:
        return [limiter.allow("login.email", key, **limit)[0] for _ in range(times)]

    for _ in range(50):                                     # spend-then-refund, as a successful sign-in does
        assert limiter.allow("login.email", "Karin@Nordlys.example|198.51.100.7", **limit)[0]
        limiter.refund("login.email", hers, **limit)
    assert spend(hers, 4) == [True] * 3 + [False]
    limiter.refund("login.email", hers, **limit)
    limiter.refund("login.email", hers, **limit)
    assert spend(hers, 3) == [True, True, False]
    for _ in range(10):                                     # a refund never mints more than the bucket holds
        limiter.refund("login.email", other, **limit)
    assert spend(other, 4) == [True] * 3 + [False]
    assert auth.login_email_key(" Karin@Nordlys.example ", "2001:db8:0:1::99") == "karin@nordlys.example|2001:db8:0:1::/64"
    assert auth.rate_limit("erase.workspace") == (6, 60.0) and auth.rate_limit("reset.ip") == (5, 3600.0)
    assert auth.rate_limit("login_any_ip.email") == (100, 3600.0) and auth.rate_limit("login.ip") == auth.RATE_LIMITS["login.ip"]
    with pytest.raises(KeyError):
        auth.rate_limit("no.such.scope")


def test_the_trusted_address_header_must_hold_exactly_one_address():
    from starlette.requests import Request

    def request(**headers: str) -> Request:
        return Request({"type": "http", "client": ("10.0.0.2", 443), "method": "GET", "path": "/",
                        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()]})

    flying = request(**{"Fly-Client-IP": " 2001:DB8::7 ", "X-Forwarded-For": "203.0.113.9"})
    assert auth.client_ip(flying) == "10.0.0.2", "no opt-in, no header"
    assert auth.client_ip(flying, "Fly-Client-IP") == "2001:db8::7"
    for junk in ("203.0.113.9, 10.0.0.1", "not-an-address", "", "198.51.100.7:8080"):
        assert auth.client_ip(request(**{"Fly-Client-IP": junk}), "Fly-Client-IP") == "10.0.0.2", junk
    assert auth.client_ip(request(), "Fly-Client-IP") == "10.0.0.2"


def test_a_failed_runs_stored_text_is_explained_only_when_there_is_something_to_say():
    from phiuto.keycheck import explain_error_text
    from phiuto.store import INTERRUPTED_ERROR

    broke = "RateLimitError: Error code: 429 - {'error': {'code': 'credit_balance_exhausted'}}"
    assert explain_error_text(broke)[0] == "no_credit"
    assert explain_error_text("LLMUnavailable: OpenAI rejected the API key (401).")[0] == "invalid_key"
    assert explain_error_text(INTERRUPTED_ERROR)[0] == "interrupted"
    code, message = explain_error_text("Could not read https://nordlys.example/: blocked 403")
    assert code == "site_unreadable" and "not worked around" in message
    for text in (None, "", "ValueError: the page said: error code: 401", "KeyError: 'leads'",
                 "A prospect wrote: the server restarted while this run was in progress", 7):
        assert explain_error_text(text) is None, text


# ── straight into the ASGI app: requests that arrive together, bodies that stall, streams ─────────
# TestClient sends one request at a time and reads a whole body before the app sees it; these drive
# the app itself, on its own event loop, so the order of what happens inside it is the test's.

PARKED = {"n_leads": 3, "review": True}
OCTETS = {"content-type": "application/octet-stream"}


def asgi_scope(tenant: Tenant, method: str, path: str, query: str = "", headers: dict | None = None) -> dict:
    sent = {"host": "127.0.0.1:8000", "x-phiuto-request": "1", "cookie": tenant.cookie, **(headers or {})}
    return {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
            "path": path, "raw_path": path.encode(), "query_string": query.encode(), "root_path": "",
            "client": ("198.51.100.7", 50_000), "server": ("127.0.0.1", 8000),
            "headers": [(k.encode(), v if isinstance(v, bytes) else v.encode()) for k, v in sent.items()]}


async def drive(app, scope: dict, receive) -> tuple[int, dict]:
    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    await app(scope, receive, send)
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return sent[0]["status"], json.loads(body) if body else {}


def body_once(data: bytes, gate: asyncio.Event | None = None, *, gone: asyncio.Event | None = None):
    """A receive() that hands over ``data`` as the whole body — after ``gate``, when there is one. The client is then
    gone, or stays until ``gone`` is set."""
    given = False

    async def receive() -> dict:
        nonlocal given
        if given:
            if gone is not None:
                await gone.wait()
            return {"type": "http.disconnect"}
        if gate is not None:
            await gate.wait()
        given = True
        return {"type": "http.request", "body": data, "more_body": False}
    return receive


async def until(predicate, timeout_s: float = 5.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while not predicate():
        assert asyncio.get_running_loop().time() < deadline, "it never got there"
        await asyncio.sleep(0.01)


def test_uploads_that_arrive_together_cannot_all_pass_one_count(serve, monkeypatch):
    """The document count is checked before the body is read and the byte quota before extraction;
    without the re-check under the workspace's lock every upload in flight passed both."""
    import phiuto.server as server

    monkeypatch.setattr(api_documents, "UPLOADS_PER_WORKSPACE", 8)          # the lock alone has to hold the quota here
    client = serve(hosted_config(max_documents=3, workspace_upload_bytes=4096))
    karin = join(client, KARIN)
    ws_id, state = karin.workspace_id, client.app.state

    def from_address(scope: dict, i: int) -> dict:
        # eight of the client's devices: one address may have only middleware.IN_FLIGHT_PER_ADDRESS state-changing requests
        # inside the app at once (B1d, audit G1), and it is the workspace's lock, not that cap, under test here
        return {**scope, "client": (f"198.51.100.{10 + i}", 50_000)}

    async def together() -> list[tuple[int, dict]]:
        gate = asyncio.Event()
        uploads = [asyncio.create_task(drive(client.app, from_address(asgi_scope(karin, "PUT", "/api/documents",
                                                                                 f"name=deck-{i}.pdf", OCTETS), i),
                                             body_once(PDF + f"%{i}\n".encode(), gate)))
                   for i in range(8)]
        await until(lambda: state.upload_slots.get(ws_id, 0) == 8)    # all eight past the early checks
        gate.set()
        return await asyncio.gather(*uploads)

    answers = client.portal.call(together)
    assert sorted(status for status, _ in answers) == [201] * 3 + [409] * 5
    assert {body["code"] for status, body in answers if status == 409} == {"too_many_documents"}
    assert len(karin.get("/api/documents").json()) == 3
    assert len(list(state.workspaces.uploads_dir(ws_id).iterdir())) == 3, "no original of a refused upload is kept"
    assert state.upload_slots == {} and state.upload_bytes == 0


def test_a_body_that_stops_arriving_is_refused_and_uploads_are_bounded_in_flight(serve, monkeypatch):
    import phiuto.server as server

    monkeypatch.setattr(api_documents, "UPLOAD_IDLE_S", 0.2)
    client = serve(hosted_config())
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    state = client.app.state

    def put(tenant: Tenant, name: str, receive):
        return drive(client.app, asgi_scope(tenant, "PUT", "/api/documents", f"name={name}", OCTETS), receive)

    async def stalls() -> tuple[int, dict]:
        sent = False

        async def receive() -> dict:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": b"Nordlys AB\n", "more_body": True}
            await asyncio.Event().wait()                               # and then nothing, ever
            raise AssertionError("unreachable")
        return await put(karin, "halv.txt", receive)

    status, body = client.portal.call(stalls)
    assert (status, body["code"]) == (408, "upload_too_slow") and "nothing was kept" in body["detail"]
    assert karin.get("/api/documents").json() == [] and state.upload_bytes == 0 and state.upload_slots == {}

    monkeypatch.setattr(api_documents, "UPLOAD_DEADLINE_S", 0.3)              # a drip that is never idle for long

    async def drips() -> tuple[int, dict]:
        async def receive() -> dict:
            await asyncio.sleep(0.05)
            return {"type": "http.request", "body": b"x", "more_body": True}
        return await put(karin, "droppar.txt", receive)

    assert client.portal.call(drips)[0] == 408
    monkeypatch.setattr(api_documents, "UPLOAD_DEADLINE_S", 300.0)
    monkeypatch.setattr(api_documents, "UPLOAD_IDLE_S", 5.0)

    async def three_at_once():
        release, taken = asyncio.Event(), []

        async def counted() -> dict:
            taken.append(1)
            return {"type": "http.request", "body": b"Hallsta Verkstad AB\n", "more_body": False}

        first = asyncio.create_task(put(karin, "a.txt", body_once(b"Nordlys AB\n", release)))
        second = asyncio.create_task(put(karin, "b.txt", body_once(b"Dalarna Mekan AB\n", release)))
        await until(lambda: state.upload_slots.get(karin_ws, 0) == 2)
        third = await put(karin, "c.txt", counted)
        neighbour = await put(sven, "d.txt", body_once(b"Hallsta Verkstad AB\n"))      # a limit per workspace
        release.set()
        return third, len(taken), await first, await second, neighbour

    karin_ws = karin.workspace_id
    third, taken, first, second, neighbour = client.portal.call(three_at_once)
    assert (third[0], third[1]["code"], taken) == (429, "upload_busy", 0), "refused before one byte was read"
    assert (first[0], second[0], neighbour[0]) == (201, 201, 201)

    monkeypatch.setattr(api_documents, "UPLOAD_BUFFER_BYTES", 48 * 1024)      # every upload in flight shares one buffer

    async def crowded():
        release, calls = asyncio.Event(), []

        async def big_then_wait() -> dict:
            calls.append(1)
            if len(calls) == 1:
                return {"type": "http.request", "body": b"x" * (32 * 1024), "more_body": True}
            await release.wait()
            return {"type": "http.request", "body": b"", "more_body": False}

        holding = asyncio.create_task(put(karin, "stor.txt", big_then_wait))
        await until(lambda: state.upload_bytes >= 32 * 1024)
        refused = await put(sven, "stor2.txt", body_once(b"y" * (32 * 1024)))
        release.set()
        return refused, await holding

    refused, held = client.portal.call(crowded)
    assert (refused[0], refused[1]["code"], held[0]) == (429, "uploads_busy", 201)
    assert state.upload_bytes == 0 and state.upload_slots == {}


def test_one_workspace_holds_only_its_share_of_the_upload_buffer_and_a_crawling_body_is_cut_off(serve, monkeypatch):
    """Found by review: two workspaces, two slots each, could hold the whole process-wide buffer by
    sending a burst and then a byte every 29 seconds — every other tenant's upload was 429 for up to
    five minutes. One workspace now holds at most a quarter of the buffer (never less than one whole
    upload), and a body that delivers less than a floor over a window is refused."""
    import phiuto.server as server

    monkeypatch.setattr(api_documents, "UPLOAD_BUFFER_BYTES", 64 * 1024)      # a quarter: 16 KiB, one whole upload
    client = serve(hosted_config(upload_max_bytes=16 * 1024))
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    state, karin_ws = client.app.state, karin.workspace_id

    def put(tenant: Tenant, name: str, receive):
        return drive(client.app, asgi_scope(tenant, "PUT", "/api/documents", f"name={name}", OCTETS), receive)

    async def shares():
        release, calls = asyncio.Event(), []

        async def big_then_wait() -> dict:
            calls.append(1)
            if len(calls) == 1:
                return {"type": "http.request", "body": b"N" * (12 * 1024), "more_body": True}
            await release.wait()
            return {"type": "http.request", "body": b"", "more_body": False}

        holding = asyncio.create_task(put(karin, "stor.txt", big_then_wait))
        await until(lambda: state.upload_held.get(karin_ws, 0) >= 12 * 1024)
        second = await put(karin, "andra.txt", body_once(b"K" * (8 * 1024)))           # 20 KiB > her 16 KiB
        neighbour = await put(sven, "granne.txt", body_once(b"S" * (8 * 1024)))        # the buffer has room for him
        release.set()
        return second, neighbour, await holding

    second, neighbour, held = client.portal.call(shares)
    assert (second[0], second[1]["code"]) == (429, "upload_busy") and "Wait for it to finish" in second[1]["detail"]
    assert (neighbour[0], held[0]) == (201, 201)
    assert state.upload_bytes == 0 and state.upload_held == {} and state.upload_slots == {}

    # the rate floor, on a compressed clock: a burst, then a byte at a time
    monkeypatch.setattr(api_documents, "UPLOAD_RATE_WINDOW_S", 0.2)
    monkeypatch.setattr(api_documents, "UPLOAD_MIN_BYTES_PER_S", 4 * 1024)

    def paced(chunks: list[bytes], every_s: float):
        queue = list(chunks)

        async def receive() -> dict:
            if not queue:
                return {"type": "http.disconnect"}
            await asyncio.sleep(every_s)
            chunk = queue.pop(0)
            return {"type": "http.request", "body": chunk, "more_body": bool(queue)}
        return receive

    async def crawl_and_walk():
        crawling = await put(karin, "droppar.txt", paced([b"D" * 4096] + [b"d"] * 20, 0.05))
        walking = await put(sven, "jamn.txt", paced([b"J" * 1024] * 10, 0.05))       # 20 KiB/s, steady
        return crawling, walking

    crawling, walking = client.portal.call(crawl_and_walk)
    assert (crawling[0], crawling[1]["code"]) == (408, "upload_too_slow") and "nothing was kept" in crawling[1]["detail"]
    assert walking[0] == 201
    assert [d["name"] for d in karin.get("/api/documents").json()] == ["stor.txt"]
    assert state.upload_bytes == 0 and state.upload_held == {} and state.upload_slots == {}


def test_the_workspace_export_is_rendered_off_the_loop_one_at_a_time_and_rate_limited(serve, monkeypatch):
    """Found by review: the export rendered the whole workspace on the shared event loop (most of a second
    for a large one, every tenant stalled meanwhile) with no scope and no cap on how many ran at once."""
    import threading

    import phiuto.server as server
    from phiuto.store import Store

    clock = FakeClock()
    client = serve(hosted_config(), limiter=RateLimiter(clock=clock))
    tenants = [join(client, f"export{i}@nordlys.example", f"Workspace {i}") for i in range(3)]
    state = client.app.state

    rendered: set[str] = set()
    real_render = api_responses.json_text

    def spy(value, **kwargs):
        if value == {"email": tenants[0].email}:
            try:
                asyncio.get_running_loop()
                rendered.add("event loop")
            except RuntimeError:
                rendered.add("thread")
        return real_render(value, **kwargs)
    monkeypatch.setattr(api_responses, "json_text", spy)
    monkeypatch.setattr(api_workspace, "EXPORTS_AT_ONCE", 2)
    first = tenants[0].get("/api/workspace/export")
    assert first.status_code == 200 and first.json()["workspace"]["id"] == tenants[0].workspace_id
    assert first.headers["content-type"] == "application/json"
    assert first.headers["content-disposition"] == f'attachment; filename="phiuto-workspace-{tenants[0].workspace_id}.json"'
    assert rendered == {"thread"}
    assert "workspace.exported" in [row["action"] for row in state.control.recent_audit(tenants[0].workspace_id)]

    assert tenants[0].get("/api/workspace/export").status_code == 200
    third = tenants[0].get("/api/workspace/export")
    assert third.status_code == 429 and int(third.headers["retry-after"]) >= 1           # two a minute
    assert tenants[1].get("/api/workspace/export").status_code == 200                   # per workspace
    clock.advance(120)

    gate = threading.Event()
    real_export = Store.export_parts

    def slow(self):
        gate.wait(10)
        yield from real_export(self)
    monkeypatch.setattr(Store, "export_parts", slow)

    def export(tenant: Tenant):
        return drive(client.app, asgi_scope(tenant, "GET", "/api/workspace/export"), body_once(b"", gone=asyncio.Event()))

    async def together():
        held = [asyncio.create_task(export(tenant)) for tenant in tenants[:2]]
        await until(lambda: len(state.exporting) == 2)
        twin, crowded = await export(tenants[0]), await export(tenants[2])
        gate.set()
        return twin, crowded, await asyncio.gather(*held)

    twin, crowded, held = client.portal.call(together)
    assert (twin[0], twin[1]["code"], crowded[0], crowded[1]["code"]) == (429, "export_busy", 429, "exports_busy")
    assert [status for status, _ in held] == [200, 200] and state.exporting == set()
    # a busy refusal handed its token back: the twin's owner still has one left this minute
    assert tenants[0].get("/api/workspace/export").status_code == 200


@pytest.mark.parametrize("ending", ["the client goes away", "the client stops reading", "the client reads too slowly",
                                    "the workspace cannot be read"])
def test_a_download_that_does_not_finish_gives_its_place_back_and_never_looks_whole(client, monkeypatch, ending: str):
    from phiuto.store import Store

    karin = join(client, KARIN)
    ws_id, exporting = karin.workspace_id, client.app.state.exporting
    store = client.app.state.workspaces.store_for(ws_id)
    for i in range(3):
        store.create_run(f"r{i}", "https://nordlys.example", {"brief": "x" * 100_000})
    if ending == "the client stops reading":        # its place is free long before the last moment a download may take
        monkeypatch.setattr(api_middleware, "SEND_IDLE_S", 0.3)
    else:
        monkeypatch.setattr(api_workspace, "EXPORT_MAX_S", 0.3)
    read: list[str] = []
    real = Store.get_run

    def one_run(self, run_id):
        read.append(run_id)
        if ending == "the workspace cannot be read":
            raise sqlite3.OperationalError("disk I/O error")
        return real(self, run_id)
    monkeypatch.setattr(Store, "get_run", one_run)
    sent: list[dict] = []

    async def go() -> None:
        gone = asyncio.Event()

        async def send(message: dict) -> None:
            sent.append(message)
            if message.get("body"):
                assert exporting == {ws_id}, "the place is held while it is written"
                assert len(read) < 3, "written as it is read, not read whole first"
                if ending == "the client goes away":
                    gone.set()
                if ending != "the workspace cannot be read":
                    await asyncio.Event().wait()

        with contextlib.suppress(sqlite3.OperationalError):     # the server drops the connection, whatever ended it
            async with asyncio.timeout(20):
                await client.app(asgi_scope(karin, "GET", "/api/workspace/export"), body_once(b"", gone=gone), send)

    client.portal.call(go)
    assert exporting == set() and sent[0]["status"] == 200
    assert not any(m["type"] == "http.response.body" and not m.get("more_body") for m in sent), "no last piece was sent"
    with pytest.raises(ValueError):
        json.loads(b"".join(m.get("body", b"") for m in sent))


def test_a_lost_deals_list_that_is_not_a_table_is_refused_because_its_people_cannot_be_removed(client):
    """Only a table can lose its person columns before it is read; anything else would be stored —
    and sent to the model — whole. A PDF was already refused (above); this is every other format."""
    karin = join(client, KARIN)
    prose = "Contact | E-mail | Phone | Company | Reason\nKarin Svensson | karin.svensson@acme.example | 070-174 06 05 | Acme AB | pris\n"
    for name, data in (("lost.txt", prose.encode()), ("lost.md", prose.encode()),
                       ("lost.json", json.dumps({"Karin Svensson": "Acme AB"}).encode()),
                       ("lost.html", f"<main><p>{prose}</p></main>".encode()), ("lost.docx", build.docx_bytes()),
                       ("lost.pptx", build.pptx_bytes())):
        refused = upload(karin, name, data, "lost_deals")
        assert (refused.status_code, refused.json()["code"]) == (415, "document_refused"), (name, refused.text)
        assert "Upload lost deals as a table" in refused.json()["detail"], name
    assert karin.get("/api/documents").json() == []
    table = upload(karin, "lost.csv", build.customer_csv(), "lost_deals")
    assert table.status_code == 201 and table.json()["kind"] == "lost_deals"


def people_xlsx() -> bytes:
    """A contact list as a workbook: one sheet, a header of person columns and a company column."""
    rows = [["Förnamn", "Efternamn", "E-post", "Telefon", "Företag"],
            ["Karin", "Testperson-Lind", "karin.lind@hallsta-verkstad.example", "070-174 06 05", "Hallsta Verkstad AB"],
            ["Sven", "Fiktivsson", "sven.fiktivsson@dalarna-mekan.example", "070-174 06 06", "Dalarna Mekan AB"]]

    def cells(number: int, row: list[str]) -> str:
        return "".join(f'<c r="{chr(65 + i)}{number}" t="inlineStr"><is><t>{build.xml_text(value)}</t></is></c>'
                       for i, value in enumerate(row))

    sheet = (f'{build.DECL}<worksheet xmlns="{build.S}"><sheetData>'
             + "".join(f'<row r="{n}">{cells(n, row)}</row>' for n, row in enumerate(rows, 1)) + "</sheetData></worksheet>")
    return build.zip_bytes({
        "[Content_Types].xml": build.content_types(
            ("/xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml")),
        "_rels/.rels": build.package_rels("xl/workbook.xml"),
        "xl/workbook.xml": (f'{build.DECL}<workbook xmlns="{build.S}" xmlns:r="{build.R}"><sheets>'
                            '<sheet name="Kontakter" sheetId="1" r:id="rId1"/></sheets></workbook>'),
        "xl/_rels/workbook.xml.rels": build.relationships(("rId1", "worksheet", "worksheets/sheet1.xml")),
        "xl/worksheets/sheet1.xml": sheet})


def test_a_contact_table_dropped_without_choosing_a_kind_is_kept_without_its_people(client):
    """``material`` is the route's default and the UI's first option, and a kind cannot be changed
    afterwards: a contact list uploaded that way must not be stored — and read by the model — whole."""
    karin = join(client, KARIN)
    for name, data in (("kontakter.csv", build.customer_csv()), ("kontakter.xlsx", people_xlsx())):
        added = karin.put("/api/documents", params={"name": name}, content=data, headers=OCTETS)     # no kind
        assert added.status_code == 201 and added.json()["kind"] == "material", added.text
        kept = karin.get(f"/api/documents/{added.json()['id']}/text").json()
        assert "Hallsta Verkstad AB" in kept["text"] and "Dalarna Mekan AB" in kept["text"], kept["text"]
        for person in ("Karin", "Testperson-Lind", "Sven", "Fiktivsson", "karin.lind", "070-174 06 05", "070-174 06 06"):
            assert person not in kept["text"], (name, person)
        assert any("without the people in it" in warning for warning in kept["warnings"]), kept["warnings"]
    exported = json.dumps(client.app.state.workspaces.store_for(karin.workspace_id).export_all(), ensure_ascii=False)
    assert "karin.lind" not in exported and "Fiktivsson" not in exported
    prose = upload(karin, "case.md", "Karin at Hallsta Verkstad AB said it saved her a week.".encode())
    assert "Karin" in karin.get(f"/api/documents/{prose.json()['id']}/text").json()["text"], "prose material is kept as read"


def test_the_same_file_as_another_kind_is_read_again_for_that_kind(client):
    karin = join(client, KARIN)
    material = upload(karin, "kunder.csv", build.customer_csv()).json()
    as_list = upload(karin, "kunder.csv", build.customer_csv(), "customers")
    assert as_list.status_code == 201 and as_list.json()["id"] != material["id"] and as_list.json()["kind"] == "customers"
    assert "Hallsta Verkstad AB" in karin.get(f"/api/documents/{as_list.json()['id']}/text").json()["text"]
    again = upload(karin, "kopia.csv", build.customer_csv(), "exclusions")       # a list kind is a list kind
    assert again.status_code == 200 and again.json()["duplicate"] and again.json()["id"] == as_list.json()["id"]
    deck = upload(karin, "deck.pdf", PDF).json()
    refused = upload(karin, "deck.pdf", PDF, "customers")
    assert (refused.status_code, refused.json()["detail"]) == (415, "Upload a list as CSV or XLSX — a PDF list cannot "
                                                                    "have its person columns removed before it is read.")
    assert [d["id"] for d in karin.get("/api/documents").json()] == [material["id"], as_list.json()["id"], deck["id"]]


def test_the_password_re_check_is_capped_per_account_exactly_like_a_login(serve, monkeypatch):
    """A stolen session re-entering guesses from address after address: each /64 has its own 10/hour
    bucket, so without the per-account cap that login has, the guesses were bounded by nothing."""
    clock = FakeClock()
    client = serve(hosted_config(), limiter=RateLimiter(clock=clock), client_ip_header="Fly-Client-IP")
    karin = join(client, KARIN)

    async def quick(password: str, _stored: str) -> bool:                # scrypt is not what this test is about
        return password == PASSWORD
    monkeypatch.setattr(auth, "verify_password_async", quick)
    guesses = [karin.post("/api/auth/password", json={"current": f"guess number {i}", "new": "en ny lösenfras här"},
                          headers={"Fly-Client-IP": f"2001:db8:{i:x}::1"}).status_code for i in range(101)]
    assert guesses == [403] * 100 + [429], "the 101st guess is refused, whatever address it comes from"
    elsewhere = {"Fly-Client-IP": "198.51.100.99"}
    assert karin.delete("/api/workspace", json={"password": "one more guess"}, headers=elsewhere).status_code == 429
    assert login(client, KARIN, PASSWORD, **elsewhere).status_code == 429, "they are the login's failures too"
    clock.advance(3600)
    changed = karin.post("/api/auth/password", json={"current": PASSWORD, "new": "en helt annan lösenfras"}, headers=elsewhere)
    assert changed.status_code == 200, "the owner's own right password is accepted once the cap refills"


def test_text_that_cannot_be_stored_is_refused_at_the_door_and_a_stored_one_breaks_nothing(client):
    karin = join(client, KARIN)
    lone = "\\ud800"                                                   # a lone surrogate, as JSON carries it

    def raw(payload: str) -> dict:
        return {"content": payload.encode(), "headers": {"Content-Type": "application/json"}}

    started = karin.post("/api/runs", **raw('{"website": "nordlys.example", "options": {"brief": "Tillverkare ' + lone + '"}}'))
    assert (started.status_code, started.json()["errors"][0]["field"]) == (422, "body.options.brief"), started.text
    assert karin.get("/api/runs").json() == []
    patched = karin.patch("/api/workspace", **raw('{"profile": {"geographies": ["SE", "x' + lone + '"]}}'))
    assert (patched.status_code, patched.json()["errors"][0]["field"]) == (422, "body.profile.geographies.1")
    keyed = karin.patch("/api/workspace", **raw('{"profile": {"x' + lone + '": 1}}'))
    assert keyed.status_code == 422 and keyed.json()["errors"][0]["field"] == "body.profile.…"
    run_id = karin.run_to("awaiting_user", options=PARKED)
    approve = karin.post(f"/api/runs/{run_id}/approve", **raw('{"stage": "model", "strategy": {"summary": "' + lone + '"}}'))
    assert approve.status_code == 422 and karin.get(f"/api/runs/{run_id}").json()["status"] == "awaiting_user"
    karin.post(f"/api/runs/{run_id}/cancel")
    await_status(client, run_id, "cancelled", karin.workspace_id)

    # a row that holds one anyway — a third party's answer, a version from before the check
    done = karin.run_to("done", options={"n_leads": 3})
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    result = store.get_run(done)["result"]
    result["leads"][0]["company"]["name"] += "\ud800"
    store.update_run(done, result_json=result)
    store.add_event(done, "info", "A note from a source.", {"quoted": "x\ud800"})
    for path in (f"/api/runs/{done}", "/api/workspace/export", f"/api/runs/{done}/events",
                 f"/api/runs/{done}/export/json", f"/api/runs/{done}/export/csv", f"/api/runs/{done}/export/html"):
        assert karin.get(path).status_code == 200, path
    assert karin.get(f"/api/runs/{done}").json()["result"]["leads"][0]["company"]["name"].endswith("\ud800")
    assert "\\ud800" in karin.get(f"/api/runs/{done}/events").text


def test_an_approval_for_a_pause_the_run_is_not_at_saves_nothing(client):
    """A stale second tab approves ``plan`` while the run waits at ``model`` (or the other way round):
    the playbook of a search in flight must not be rewritten, and no approval recorded."""
    from phiuto.strategy import GtmStrategy

    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options=PARKED)
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    before = store.get_run(run_id)
    assert before["stage"] == "model"
    draft = before["strategy"] or GtmStrategy(mode="lite", content_key="ck-nordlys").model_dump(mode="json")
    stale = karin.post(f"/api/runs/{run_id}/approve",
                       json={"stage": "plan", "strategy": {**draft, "summary": "EDITED in a stale tab"}})
    assert stale.json() == {"ok": False}
    assert store.latest_strategy(status="approved") is None and store.get_run(run_id)["strategy"] == before["strategy"]
    assert "strategy.approved" not in [row["action"] for row in client.app.state.control.recent_audit(karin.workspace_id)]
    assert (store.get_run(run_id)["status"], store.get_run(run_id)["stage"]) == ("awaiting_user", "model")
    assert karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model"}).json() == {"ok": True}
    karin.post(f"/api/runs/{run_id}/cancel")


ERASED, ERASED_DOMAIN = "Karin Lindqvist-Testperson", "hallsta-verkstad.example"


def test_an_edit_made_from_a_copy_an_erasure_has_since_rewritten_saves_nothing(client, monkeypatch):
    """Found by review: the browser loaded the review, the person was erased while the run waited, and
    approving the old copy with one correction wrote her back — into the run's playbook and into a new
    APPROVED version that every later run reuses, as the seller's own edit — while ``is_erased`` still
    said she was erased. An edit now carries the token of the copy it was made from."""
    from phiuto.strategy import GtmStrategy

    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options=PARKED)
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    draft = store.get_run(run_id)["strategy"] or GtmStrategy(mode="lite", content_key="ck-nordlys").model_dump(mode="json")
    store.set_run_strategy(run_id, {**draft, "summary": f"Start with {ERASED}, who owns purchasing."})
    shown = karin.get(f"/api/runs/{run_id}").json()                  # what the browser's editor is built from
    assert ERASED in shown["strategy"]["summary"] and shown["review_token"]
    assert karin.post("/api/erase", json={"name": ERASED, "domain": ERASED_DOMAIN}).json()["runs_rewritten"] == 1
    assert ERASED not in json.dumps(store.get_run(run_id)["strategy"], ensure_ascii=False)

    corrected = {**shown["strategy"], "summary": shown["strategy"]["summary"] + " Värmland first."}
    assert shown["model"], "the model pause shows the Product Model it read"
    for body in ({"strategy": corrected, "review_token": shown["review_token"]},     # the old copy, edited
                 {"strategy": corrected},                                           # an edit that says nothing
                 {"model": shown["model"], "review_token": shown["review_token"]}):  # the model is the same copy
        stale = karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model", **body})
        assert (stale.status_code, stale.json()["code"]) == (409, "review_stale"), stale.text
        assert "Nothing was saved" in stale.json()["detail"] and ERASED not in stale.text
    assert ERASED not in json.dumps(store.get_run(run_id), ensure_ascii=False)
    assert store.latest_strategy(status="approved") is None and ERASED not in karin.get("/api/strategy").text
    assert store.get_run(run_id)["status"] == "awaiting_user", "the run still waits for an answer"
    assert "strategy.approved" not in [row["action"] for row in client.app.state.control.recent_audit(karin.workspace_id)]

    # an erasure still running in its thread refuses the edit too, whatever token it carries
    fresh = karin.get(f"/api/runs/{run_id}").json()
    assert fresh["review_token"] != shown["review_token"] and ERASED not in json.dumps(fresh, ensure_ascii=False)
    corrected = {**fresh["strategy"], "summary": fresh["strategy"]["summary"] + " Värmland first."}
    karin_ws = karin.workspace_id
    with monkeypatch.context() as busy:
        busy.setattr(client.app.state.workspaces, "erasing", lambda ws_id: ws_id == karin_ws)
        during = karin.post(f"/api/runs/{run_id}/approve",
                            json={"stage": "model", "strategy": corrected, "review_token": fresh["review_token"]})
        assert (during.status_code, during.json()["code"]) == (409, "review_stale")

    # reloaded, the editor is built from the erased copy, and the same correction goes through
    approved = karin.post(f"/api/runs/{run_id}/approve",
                          json={"stage": "model", "strategy": corrected, "review_token": fresh["review_token"]})
    assert approved.json() == {"ok": True}
    latest = karin.get("/api/strategy").json()
    assert latest["status"] == "approved" and latest["summary"].endswith("Värmland first.")
    assert ERASED not in json.dumps(latest, ensure_ascii=False)
    assert ERASED not in json.dumps(store.get_run(run_id)["strategy"], ensure_ascii=False)
    assert store.is_erased(ERASED, ERASED_DOMAIN)
    karin.post(f"/api/runs/{run_id}/cancel")


async def watch(app, tenant: Tenant, path: str, headers: dict | None = None, when_started=None) -> str:
    """One event stream, read to its end the way a browser reads it."""
    frames: list[str] = []

    async def receive() -> dict:
        await asyncio.Event().wait()                                   # the browser never hangs up
        raise AssertionError("unreachable")

    async def send(message: dict) -> None:
        if message["type"] == "http.response.body" and message.get("body"):
            frames.append(message["body"].decode("utf-8"))
            if when_started is not None and len(frames) == 1:
                when_started()

    await app(asgi_scope(tenant, "GET", path, headers=headers), receive, send)
    return "".join(frames)


def test_an_event_stream_ends_when_its_session_does(client, monkeypatch):
    """A second session of the account (a stolen cookie) holds the run's stream open; the owner
    changes the password. The stream must not go on delivering the run's companies to it."""
    import phiuto.server as server

    monkeypatch.setattr(api_runs, "_STREAM_TICK_S", 0.02)
    monkeypatch.setattr(api_runs, "_SESSION_RECHECK_TICKS", 2)
    karin = join(client, KARIN)
    ws_id, run_id = karin.workspace_id, karin.run_to("awaiting_user", options=PARKED)
    other = Tenant(client).adopt(Tenant(client).post("/api/auth/login", json={"email": KARIN, "password": PASSWORD}))
    change = asgi_scope(karin, "POST", "/api/auth/password", headers={"content-type": "application/json"})
    body = json.dumps({"current": PASSWORD, "new": "en helt annan lösenfras"}).encode()
    changing: list[asyncio.Task] = []

    def started() -> None:
        changing.append(asyncio.get_running_loop().create_task(drive(client.app, change, body_once(body))))

    text = client.portal.call(watch, client.app, other, f"/api/runs/{run_id}/events", None, started)
    assert client.portal.call(lambda: changing[0]) == (200, {"ok": True, "other_sessions_ended": 1})
    assert text.rstrip().endswith('event: end\ndata: {"status": "signed_out"}'), text[-300:]
    assert client.app.state.runs.live_run_ids(ws_id) == [run_id], "the run itself goes on"
    client.portal.call(lambda: client.app.state.runs.cancel(ws_id, run_id))


def test_one_stream_lasts_a_bounded_time_and_the_reconnect_resumes_where_it_left_off(client, monkeypatch):
    """So a shutdown never waits on an open stream, and every reconnect checks the session again."""
    import phiuto.server as server

    monkeypatch.setattr(api_runs, "STREAM_MAX_S", 0.3)
    monkeypatch.setattr(api_runs, "_STREAM_TICK_S", 0.02)
    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options=PARKED)
    path = f"/api/runs/{run_id}/events"
    first = client.portal.call(watch, client.app, karin, path)
    assert first.startswith("retry: 1000\n\n") and "event: end" not in first, "it closes; the browser reconnects"
    ids = [int(n) for n in re.findall(r"^id: (\d+)$", first, re.M)]
    assert ids == sorted(ids) and ids
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    store.add_event(run_id, "info", "Something new while the browser was reconnecting.", {})
    second = client.portal.call(watch, client.app, karin, path, {"last-event-id": str(ids[-1])})
    assert [int(n) for n in re.findall(r"^id: (\d+)$", second, re.M)] == [ids[-1] + 1], "nothing twice, nothing lost"
    assert "Something new" in second
    karin.post(f"/api/runs/{run_id}/cancel")
    await_status(client, run_id, "cancelled", karin.workspace_id)
    assert client.portal.call(watch, client.app, karin, path).rstrip().endswith('data: {"status": "cancelled"}')


def test_one_workspace_cannot_hold_every_place_with_event_streams(serve, monkeypatch):
    """A stream is open for as long as its run is live. With no bound of their own, one account's streams took every
    place in the server and everyone else was answered 503, sign-in included."""
    monkeypatch.setattr(api_runs, "STREAM_MAX_S", 60.0)                  # held until the client goes, not by the clock
    client = serve(hosted_config(limit_concurrency=20))                  # half of it: ten streams for everyone together
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    paths = {who: f"/api/runs/{who.run_to('awaiting_user', options=PARKED)}/events" for who in (karin, sven)}

    async def hold(who: Tenant):
        """One stream held open: its status, and ``leave()``, which is the client going away."""
        gone, status = asyncio.Event(), asyncio.get_running_loop().create_future()

        async def receive() -> dict:
            await gone.wait()
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            if message["type"] == "http.response.start":
                status.set_result(message["status"])

        task = asyncio.create_task(client.app(asgi_scope(who, "GET", paths[who]), receive, send))

        async def leave() -> None:
            gone.set()
            await task

        return await asyncio.wait_for(status, 5), leave

    mine = [client.portal.call(hold, karin) for _ in range(8)]
    assert [status for status, _ in mine] == [200] * 8
    ninth = karin.get(paths[karin])
    assert (ninth.status_code, ninth.json()["code"], ninth.headers["retry-after"]) == (429, "streams_busy", "5")
    theirs = [client.portal.call(hold, sven) for _ in range(2)]
    assert [status for status, _ in theirs] == [200, 200]
    assert sven.get(paths[sven]).status_code == 429, "half of the places are the most the streams may hold"
    assert sven.get("/api/session").status_code == 200, "so everyone else is still answered"
    client.portal.call(mine.pop()[1])                                    # one client goes away: its place is free
    mine.append(client.portal.call(hold, karin))
    assert mine[-1][0] == 200
    for _status, leave in mine + theirs:
        client.portal.call(leave)
    assert not client.app.state.event_streams, "every place was given back"


def test_the_resume_inputs_of_the_event_stream_cannot_break_it(client):
    karin = join(client, KARIN)
    run_id = karin.run_to("done", options={"n_leads": 3})
    whole = karin.get(f"/api/runs/{run_id}/events").text
    assert karin.get(f"/api/runs/{run_id}/events", params={"after": 2 ** 63}).status_code == 422
    for garbage in (b"\xb2", "٣".encode(), b"99999999999999999999", b"-1", b"1e3", b" "):
        answer = karin.get(f"/api/runs/{run_id}/events", headers={"Last-Event-ID": garbage})
        assert answer.status_code == 200 and answer.text == whole, garbage     # garbage falls back to ?after


def test_a_stored_row_this_version_cannot_read_is_a_409_and_no_value_reaches_the_log(client, caplog, monkeypatch):
    person = "Karin Lindqvist-Testperson"
    karin = join(client, KARIN)
    run_id = karin.run_to("done", options={"n_leads": 3})
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    result = store.get_run(run_id)["result"]
    result["leads"][0]["person"] = {"name": {"full": person}}          # a shape an older version stored
    store.update_run(run_id, result_json=result)
    with caplog.at_level(logging.DEBUG):
        for fmt in ("csv", "html"):
            refused = karin.get(f"/api/runs/{run_id}/export/{fmt}")
            assert (refused.status_code, refused.json()["code"]) == (409, "stored_shape"), fmt
        exported = karin.get(f"/api/runs/{run_id}/export/json")
        assert exported.status_code == 200 and person in exported.text, "the JSON export still has everything"
        # and an error nobody expected: its type and where it happened are logged, never its text
        monkeypatch.setattr(client.app.state.workspaces, "store_for", lambda _ws: (_ for _ in ()).throw(
            RuntimeError(f"could not read the row of {person}")))
        assert karin.get("/api/runs").status_code == 500
    assert person not in caplog.text and "Lindqvist" not in caplog.text
    assert "unhandled RuntimeError serving GET /api/runs" in caplog.text


def test_erasures_have_a_daily_allowance_per_workspace(serve):
    """Every erasure suppresses the person for EVERY workspace. The index does record which one
    asked, so the operator can lift an entry — but only after noticing it, which is why six a minute
    from one workspace must still not become eight thousand a day."""
    clock = FakeClock()
    client = serve(hosted_config(), limiter=RateLimiter(clock=clock))
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    codes = []
    for first, second in itertools.islice(itertools.product("abc", string.ascii_lowercase), 51):     # no digit in a name
        name = f"Ingen Alls{first}{second}"
        codes.append(karin.post("/api/erase", json={"name": name, "domain": "ingen.example"}).status_code)
        clock.advance(11)                                              # under six a minute: only the day can refuse
    assert codes == [200] * 50 + [429]
    assert sven.post("/api/erase", json={"name": "Ingen Alls", "domain": "ingen.example"}).status_code == 200
    clock.advance(86_400 / 50)
    assert karin.post("/api/erase", json={"name": "Ingen Allsson", "domain": "ingen.example"}).status_code == 200


def test_the_re_issued_cookie_never_outlives_the_session_it_carries(serve):
    now = [datetime(2026, 9, 21, 12, 0, tzinfo=timezone.utc)]
    client = serve(hosted_config(session_days=14, session_max_days=90), clock=lambda: now[0])
    karin = join(client, KARIN)
    fresh = karin.get("/api/session").headers["set-cookie"]
    assert f"Max-Age={14 * 86_400}" in fresh or f"Max-Age={14 * 86_400 - 1}" in fresh, fresh
    born = now[0]
    for _ in range(6):
        now[0] += timedelta(days=13)
        assert karin.get("/api/session").json()["authenticated"]
    now[0] = born + timedelta(days=89)
    late = karin.get("/api/session")
    assert late.json()["authenticated"] and "Max-Age=86400" in late.headers["set-cookie"], late.headers["set-cookie"]


def test_a_deleted_account_leaves_nothing_readable_in_the_control_database(settings):
    """The control plane zeroes what it deletes and folds its write-ahead log back — the rows of a
    deleted account are not in the file, the -wal beside it, or any backup taken afterwards."""
    from starlette.testclient import TestClient

    from phiuto.server import create_app

    canary, company = "Sven Fiktivsson-Kanarie", "Kanarieverkstad AB"

    def control_bytes() -> bytes:
        return b"".join(p.read_bytes() for p in sorted(settings.data_dir.glob("control.sqlite3*")) if p.is_file())

    with TestClient(create_app(settings, hosted_config()), base_url=BASE_URL) as client:
        karin = join(client, KARIN, company)
        assert karin.patch("/api/workspace", json={"website": "kanarie.example",
                                                   "profile": {"brief": f"Ring {canary} först"}}).status_code == 200
        assert canary.encode() in control_bytes(), "the positive control: it was there"
        assert karin.delete("/api/workspace", json={"password": PASSWORD}).json() == {"ok": True}
        while_open = control_bytes()
    after = control_bytes()
    for blob in (while_open, after):
        for gone in (KARIN, canary, company, "kanarie.example", "scrypt$"):
            assert gone.encode() not in blob, gone


def test_the_weekly_capacity_is_clamped_like_every_other_number(client):
    from phiuto.models import RunOptions
    from phiuto.tenancy import clamp_options

    hosting = hosted_config()
    assert clamp_options(RunOptions(capacity_per_week=-40), hosting).capacity_per_week == 1
    assert clamp_options(RunOptions(capacity_per_week=10 ** 4300), hosting).capacity_per_week == 1000
    assert clamp_options(RunOptions(capacity_per_week=25), hosting).capacity_per_week == 25
    assert clamp_options(RunOptions(), hosting).capacity_per_week is None
    karin = join(client, KARIN)
    assert karin.patch("/api/workspace", json={"profile": {"capacity_per_week": -40}}).json()["profile"] == \
        {"capacity_per_week": 1}
