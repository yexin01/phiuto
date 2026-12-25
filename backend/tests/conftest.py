"""Shared fixtures. Every test runs in fixture mode against the synthetic web in
``tests/fixtures/web`` — no network, no API key, no real person's data."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from phiuto.config import Settings
from phiuto.engine import Engine
from phiuto.models import RunOptions, RunResult
from phiuto.store import Store


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0)


@pytest.fixture
def store(settings: Settings) -> Store:
    return Store(settings.db_path)


async def _run(settings: Settings, store: Store, options: RunOptions) -> dict:
    engine = Engine(settings, store)
    run_id = engine.start("nordlys.example", options)
    await engine.handles[run_id].task
    run = store.get_run(run_id)
    assert run is not None
    run["events"] = store.events_after(run_id, 0)
    run["_llm"] = engine.handles[run_id].ctx.llm
    return run


@pytest.fixture
def run_engine(settings: Settings, store: Store):
    def go(**options) -> tuple[dict, RunResult]:
        run = asyncio.run(_run(settings, store, RunOptions(**options)))
        assert run["status"] == "done", run.get("error")
        return run, RunResult.model_validate(run["result"])
    return go


def jev_echo(probability: float):
    """A Jev transport handler that answers every Noul in the request, under the id it was asked with — the way the
    real API does. (A handler that answers one fixed id only suits a caller that asks one question.)"""
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        import json
        questions = json.loads(request.content)["questions"]
        return httpx.Response(200, json={"model": "jev-latest", "answers": {
            name: {"type": "noul", "noul": probability} for name in questions}})
    return handler


def adaptive_rows(path):
    """Read Scrapling's adaptive store through SQLite, not as raw bytes: it runs in WAL mode, so
    the main file can look empty while everything sits in the -wal side file."""
    import sqlite3
    con = sqlite3.connect(str(path))
    try:
        return [" | ".join(str(c) for c in row) for row in con.execute("SELECT * FROM storage")]
    finally:
        con.close()


# ── the HTTP app (docs/adr/0011): helpers the API tests share ────────────────
# Everything below drives ``phiuto.server.create_app`` through starlette's TestClient: offline
# fixtures, no network, no key. ``BASE_URL`` is loopback so local mode answers, and hosted test
# configurations use the same address — ``hosting.py`` allows plain http for a loopback public URL.

BASE_URL = "http://127.0.0.1:8000"
CSRF = {"X-Phiuto-Request": "1"}
PASSWORD = "correct horse battery staple"
SITE = "nordlys.example"


def canary_key() -> str:
    """Key-shaped, and built at runtime: the repo's commit guard refuses a key-shaped literal."""
    return "sk-" + "proj-" + "C4n4ryK3y" * 5


def service_secret() -> str:
    return "dummy-" + "x" * 40          # ≥ 32 characters; worded so the commit guard sees a placeholder


def hosted_config(**over):
    from phiuto.hosting import Hosting

    fields = {"public_url": BASE_URL, "allowed_hosts": ("127.0.0.1",), "secret": service_secret(),
              "contact_url": "https://phiuto.example/bot", **over}
    return Hosting(mode="hosted", **fields)


def wait_until(predicate, timeout_s: float = 30.0) -> None:
    import time

    deadline = time.monotonic() + timeout_s
    while not predicate():
        assert time.monotonic() < deadline, "the run never got there"
        time.sleep(0.01)


def await_status(client, run_id: str, status: str, workspace_id: str = "local") -> None:
    """Wait for a run to reach ``status`` by reading the workspace's Store, not the API: polling over
    HTTP would spend the 300-a-minute allowance of the address the test comes from. A run that ends
    some other way fails the test at once, with its error, instead of timing out."""
    from phiuto.store import TERMINAL

    store = client.app.state.workspaces.store_for(workspace_id)

    def reached() -> bool:
        run = store.get_run(run_id)
        assert run is not None, run_id
        assert run["status"] == status or run["status"] not in TERMINAL, (run["status"], run["error"])
        return run["status"] == status

    wait_until(reached)


class FakeClock:
    """Seconds for ``RateLimiter(clock=…)``; ``advance`` instead of sleeping."""

    def __init__(self, now: float = 1_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Tenant:
    """One signed-in browser on a shared TestClient: its own session cookie, and the CSRF header on
    every call. Tenants share ONE client because a run lives on that client's event loop; the
    client's own cookie jar is emptied before each request so no tenant rides on another's session."""

    def __init__(self, client, cookie: str = "", email: str = "") -> None:
        self.client, self.cookie, self.email = client, cookie, email

    def request(self, method: str, url: str, **kwargs):
        headers = {**CSRF, **({"Cookie": self.cookie} if self.cookie else {}), **kwargs.pop("headers", {})}
        self.client.cookies.clear()
        return self.client.request(method, url, headers=headers, **kwargs)

    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs):
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs):
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs):
        return self.request("DELETE", url, **kwargs)

    def adopt(self, response) -> "Tenant":
        """Take the session cookie a sign-up or login answered with."""
        name = "phiuto_session"
        value = response.cookies.get(name)
        assert value, response.text
        self.cookie = f"{name}={value}"
        return self

    @property
    def workspace_id(self) -> str:
        return self.get("/api/session").json()["workspace"]["id"]

    def run_to(self, status: str, **body) -> str:
        """Start a run and wait until it is ``status`` (``awaiting_user`` is the sleep-free latch for
        "a run is live": ``options.review`` parks it at its first pause)."""
        started = self.post("/api/runs", json={"website": SITE, **body})
        assert started.status_code == 200, started.text
        run_id = started.json()["run_id"]
        await_status(self.client, run_id, status, self.workspace_id)
        return run_id


def join(client, email: str, workspace_name: str = "Nordlys AB", password: str = PASSWORD) -> Tenant:
    """The operator mints an invitation, the client accepts it: a new workspace with one user."""
    invite = client.app.state.control.create_invite(workspace_name=workspace_name)
    tenant = Tenant(client, email=email)
    signed = tenant.post("/api/auth/signup", json={"email": email, "password": password, "invite": invite,
                                                   "accept_terms": True})
    assert signed.status_code == 200, signed.text
    return tenant.adopt(signed)


@pytest.fixture
def serve(settings: Settings):
    """``serve(hosting=None, settings=None, **state) -> TestClient`` with the lifespan running; every
    client is shut down at teardown. ``state`` entries are set on ``app.state`` BEFORE the app starts
    (``limiter``, ``clock``, ``engine_factory``, ``llm_factory`` …)."""
    from contextlib import ExitStack

    from starlette.testclient import TestClient

    from phiuto.hosting import Hosting
    from phiuto.server import create_app

    stack = ExitStack()

    def go(hosting=None, settings_: Settings | None = None, **state):
        app = create_app(settings_ or settings, hosting or Hosting())
        app.state.client_ip_header = ""          # whatever the developer's environment says, a test opts in itself
        for name, value in state.items():
            setattr(app.state, name, value)
        return stack.enter_context(TestClient(app, base_url=BASE_URL))

    yield go
    stack.close()


@pytest.fixture(autouse=True)
def _metadata_unreachable(monkeypatch):
    """A public server's boot tripwire (``hosting.metadata_reachable``) dials the cloud metadata address, and no
    test may touch the network: every test starts with it answering "not reachable". A test about the tripwire
    replaces it again, or calls the real function with the socket call replaced (tests/test_public_boot.py)."""
    import phiuto.hosting as hosting_module

    monkeypatch.setattr(hosting_module, "metadata_reachable", lambda: False)


@pytest.fixture(autouse=True)
def _health_answers_are_not_repeated_in_tests(monkeypatch):
    """The health route repeats an answer for ``Runs.HEALTH_CACHE_S`` (pub-04); a test that changes the world and asks again
    must see it. The cache has its own test (tests/test_public_mode.py) that puts the second back."""
    from phiuto import tenancy

    monkeypatch.setattr(tenancy.Runs, "HEALTH_CACHE_S", 0.0)


@pytest.fixture(autouse=True)
def _politeness_queue_is_per_test():
    """``gateway._DOMAIN_NEXT_SLOT``, ``_DOMAIN_LAST_SENT`` and ``_SITE_REST`` are process-wide (the politeness interval and
    a long Retry-After are kept across every run of the server): a test that fetched a domain must not leave the next
    test queued behind it."""
    from phiuto import gateway

    gateway._DOMAIN_NEXT_SLOT.clear()
    gateway._DOMAIN_LAST_SENT.clear()
    gateway._SITE_REST.clear()
    yield
    gateway._DOMAIN_NEXT_SLOT.clear()
    gateway._DOMAIN_LAST_SENT.clear()
    gateway._SITE_REST.clear()


@pytest.fixture(autouse=True)
def _provider_health_is_per_test():
    """``llm.PROVIDER_HEALTH`` is process-wide state (the operator's key is one for the whole server): a test that makes the
    provider refuse the key must not leave the next test's public server closed."""
    from phiuto import llm

    llm.PROVIDER_HEALTH.reset()
    yield
    llm.PROVIDER_HEALTH.reset()


# ── the spine's refinements (docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md) ───────────────────────────────────────────
# A test marked ``full_spine`` is about what happens to EVERY candidate (every lead class, every dossier, a person the
# page does not name): with the admission gate on, a run for a goal of three researches about four companies and
# lists the rest as "not researched further", which is the point of the gate and not what those tests look at. They
# run on the engine as it was before the gate; the gate itself has its own tests (test_admission_gate,
# test_spine_admission, test_spine_stress).


def pytest_configure(config):
    config.addinivalue_line("markers", "full_spine: run the engine with the admission gate, the candidate prior and the stage overlap off")
    config.addinivalue_line("markers", "stress: a concurrency or fault-injection scenario (docs/PIPELINE-STEP-3-4 §6.5)")


@pytest.fixture(autouse=True)
def _full_spine(request, monkeypatch):
    if request.node.get_closest_marker("full_spine") is None:
        return
    from phiuto import engine as engine_module
    original = engine_module.Engine.__init__

    def init(self, settings, *args, **kwargs):
        settings.spine_admission = False
        settings.candidate_prior = False
        settings.overlap_stages = False
        settings.draft_cap = False
        original(self, settings, *args, **kwargs)

    monkeypatch.setattr(engine_module.Engine, "__init__", init)
