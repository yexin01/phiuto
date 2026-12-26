"""Restarts, shutdowns and caps, seen from the API (docs/adr/0011; spec §5.4).

Approvals, keys and tasks live in memory, so a restart leaves nothing behind a ``running`` row. The
server says so honestly: the row becomes ``interrupted`` at boot, its event stream ends, and what it
had found stays exportable. ``options.review`` parks a run at its first pause — the sleep-free latch
for "a run is live" that every test here uses."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from starlette.testclient import TestClient

from phiuto import server, tenancy
from phiuto.config import Settings
from phiuto.engine import RunHandle
from phiuto.hosting import Hosting
from phiuto.models import RunOptions
from phiuto.server import create_app
from phiuto.store import INTERRUPTED_ERROR, INTERRUPTED_MESSAGE, LOST_ERROR, LOST_MESSAGE, Store
from tests.conftest import BASE_URL, CSRF, PASSWORD, SITE, Tenant, await_status, hosted_config, join, wait_until

KARIN, SVEN = "karin@nordlys.example", "sven@dalarna-mekan.example"
PARKED = {"n_leads": 3, "review": True}


def boot(settings: Settings, hosting: Hosting) -> TestClient:
    return TestClient(create_app(settings, hosting), base_url=BASE_URL)


def sign_in(client: TestClient, email: str) -> Tenant:
    return Tenant(client).adopt(Tenant(client).post("/api/auth/login", json={"email": email, "password": PASSWORD}))


def test_a_run_that_was_in_progress_when_the_server_died_is_interrupted_at_boot_and_its_stream_ends(settings):
    with boot(settings, hosted_config()) as first:
        ws_id = join(first, KARIN).workspace_id
    # the process died mid-run: a row nothing stands behind, written the way the engine writes it
    db = settings.data_dir / "ws" / ws_id / "phiuto.sqlite3"
    store = Store(db)
    store.create_run("a" * 12, f"https://{SITE}/", RunOptions(n_leads=3).model_dump())
    store.update_run("a" * 12, status="running", stage="find", result_json={"leads": [], "rejected": [], "partial": True})
    store.add_event("a" * 12, "stage", "Searching — companies flow individually through the spine", {})
    store.create_run("b" * 12, f"https://{SITE}/", {})
    store.update_run("b" * 12, status="awaiting_user", stage="model")
    store.create_run("c" * 12, f"https://{SITE}/", {})
    store.update_run("c" * 12, status="done", stage="deliver")
    store.close()

    with boot(settings, hosted_config()) as second:
        karin = sign_in(second, KARIN)
        rows = {r["id"]: r["status"] for r in karin.get("/api/runs").json()}
        assert rows == {"a" * 12: "interrupted", "b" * 12: "interrupted", "c" * 12: "done"}
        run = karin.get(f"/api/runs/{'a' * 12}").json()
        assert run["error"] == INTERRUPTED_ERROR and run["error_help"]["code"] == "interrupted"
        assert "Run again" in run["error_help"]["message"]
        assert run["result"]["partial"] is True, "what it had found is kept"
        stream = karin.get(f"/api/runs/{'a' * 12}/events")          # returns at all = the stream ended
        assert INTERRUPTED_MESSAGE in stream.text and stream.text.rstrip().endswith('data: {"status": "interrupted"}')
        assert karin.get(f"/api/runs/{'a' * 12}/export/json").status_code == 200
        assert karin.post(f"/api/runs/{'a' * 12}/approve", json={"stage": "model"}).json() == {"ok": False}
        assert karin.post(f"/api/runs/{'a' * 12}/cancel").json() == {"ok": False}
        # nothing of it counts against the workspace: the next run starts
        assert karin.run_to("done", options={"n_leads": 3})


def test_local_mode_reconciles_its_one_database_too(settings):
    store = Store(settings.db_path)
    store.create_run("d" * 12, f"https://{SITE}/", {})
    store.update_run("d" * 12, status="queued")
    store.close()
    with boot(settings, Hosting()) as client:
        assert client.get(f"/api/runs/{'d' * 12}").json()["status"] == "interrupted"
        assert "event: end" in client.get(f"/api/runs/{'d' * 12}/events").text


def full_disk(monkeypatch) -> None:
    """From the search on, no run's row can be written."""
    real = Store.update_run

    def update(self, run_id, **fields):
        if fields.get("stage") == "find" or fields.get("status") in ("failed", "cancelled", "done"):
            raise sqlite3.OperationalError("database or disk is full")
        return real(self, run_id, **fields)
    monkeypatch.setattr(Store, "update_run", update)


@pytest.mark.parametrize("hosting", [Hosting(), hosted_config()], ids=["local", "hosted"])
def test_a_run_whose_end_could_not_be_written_is_closed_once_it_can_be(settings, monkeypatch, hosting):
    """The disk was full while it ended: it said "running" until the next restart, and Cancel did nothing."""
    with boot(settings, hosting) as client:
        them = join(client, KARIN) if hosting.hosted else Tenant(client)
        runs = client.app.state.runs
        with monkeypatch.context() as full:
            full_disk(full)
            run_id = them.post("/api/runs", json={"website": SITE, "options": {"n_leads": 3}}).json()["run_id"]
            wait_until(lambda: runs._unwritten)  # noqa: SLF001 — it was tried, and refused
            assert runs.reconcile_lost() == 0, "a row younger than a minute may be about to be claimed"
        assert them.get(f"/api/runs/{run_id}").json()["status"] == "running"
        runs._clock = lambda: datetime.now(timezone.utc) + timedelta(minutes=2)  # noqa: SLF001
        assert runs.reconcile_lost() == 1 and runs.reconcile_lost() == 0
        run = them.get(f"/api/runs/{run_id}").json()
        assert (run["status"], run["error"], run["error_help"]["code"]) == ("interrupted", LOST_ERROR, "interrupted")
        stream = them.get(f"/api/runs/{run_id}/events").text
        assert LOST_MESSAGE in stream and stream.rstrip().endswith('data: {"status": "interrupted"}')


def test_cancel_closes_a_run_whose_terminal_was_closed_and_leaves_one_that_is_still_going(settings):
    """``python -m phiuto run`` beside the server. The kernel drops the claim of a process that dies."""
    with boot(settings, Hosting()) as client:
        store = client.app.state.workspaces.store_for("local")
        for run_id in ("a" * 12, "b" * 12):
            store.create_run(run_id, f"https://{SITE}/", {})
            store.update_run(run_id, status="running")
        claim = tenancy.claim_run(settings.data_dir, "b" * 12)
        client.app.state.runs._clock = lambda: datetime.now(timezone.utc) + timedelta(minutes=2)  # noqa: SLF001
        cancel = {run_id: Tenant(client).post(f"/api/runs/{run_id}/cancel").json()["ok"] for run_id in ("a" * 12, "b" * 12)}
        assert cancel == {"a" * 12: True, "b" * 12: False}
        assert client.app.state.runs.reconcile_lost() == 0
        assert [store.get_run(run_id)["status"] for run_id in ("a" * 12, "b" * 12)] == ["interrupted", "running"]
        tenancy.release_run(settings.data_dir, "b" * 12, claim)
        assert client.app.state.runs.reconcile_lost() == 1


def test_a_look_at_a_claim_while_it_is_being_made_does_not_lose_it(tmp_path, monkeypatch):
    """The server looks every minute; one look between the file and its lock made a terminal's run unclaimed for good."""
    lock, looks = tenancy.fcntl.flock, []

    def a_look_first(fd, how):
        if not looks:
            looks.append("now")
            assert not tenancy.claimed_elsewhere(tmp_path, "a" * 12)
        return lock(fd, how)
    monkeypatch.setattr(tenancy.fcntl, "flock", a_look_first)
    claim = tenancy.claim_run(tmp_path, "a" * 12)
    assert looks and claim is not None and tenancy.claimed_elsewhere(tmp_path, "a" * 12)
    tenancy.release_run(tmp_path, "a" * 12, claim)
    assert not tenancy.claimed_elsewhere(tmp_path, "a" * 12)


def test_the_server_looks_for_lost_runs_by_itself(settings, monkeypatch):
    monkeypatch.setattr(server, "RECONCILE_EVERY_S", 0.01)
    with boot(settings, Hosting()) as client:
        store = client.app.state.workspaces.store_for("local")
        store.create_run("a" * 12, f"https://{SITE}/", {})
        client.app.state.runs._clock = lambda: datetime.now(timezone.utc) + timedelta(minutes=2)  # noqa: SLF001
        wait_until(lambda: store.get_run("a" * 12)["status"] == "interrupted")


def test_a_shutdown_marks_live_runs_interrupted_not_cancelled(settings):
    with boot(settings, hosted_config()) as client:
        karin = join(client, KARIN)
        ws_id, run_id = karin.workspace_id, karin.run_to("awaiting_user", options=PARKED)
        assert client.app.state.runs.active(ws_id) == 1
    store = Store(settings.data_dir / "ws" / ws_id / "phiuto.sqlite3")
    run = store.get_run(run_id)
    assert (run["status"], run["error"]) == ("interrupted", INTERRUPTED_ERROR), "nobody cancelled it: the server went away"
    assert store.events_after(run_id, 0)[-1]["message"] == INTERRUPTED_MESSAGE
    # …and the engine's own cancel path stayed quiet: a client must not read a cancel nobody made
    messages = [e["message"] for e in store.events_after(run_id, 0)]
    assert "Run cancelled." not in messages and messages.count(INTERRUPTED_MESSAGE) == 1, messages
    store.close()
    with boot(settings, hosted_config()) as again:                   # and the next boot finds nothing left to reconcile
        assert sign_in(again, KARIN).get(f"/api/runs/{run_id}").json()["status"] == "interrupted"


def test_the_caps_answer_429_with_a_reason_and_a_cancelled_run_frees_its_slot(serve):
    client = serve(hosted_config(max_runs_per_workspace=1, max_runs_global=2))
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    tove = join(client, "tove@varmland-stal.example", "Värmland Stål AB")
    parked = karin.run_to("awaiting_user", options=PARKED)
    busy = karin.post("/api/runs", json={"website": SITE})
    assert (busy.status_code, busy.json()["code"], busy.headers["retry-after"]) == (429, "workspace_busy", "60")
    assert "already in progress" in busy.json()["detail"]

    sven.run_to("awaiting_user", options=PARKED)
    full = tove.post("/api/runs", json={"website": SITE})
    assert (full.status_code, full.json()["code"]) == (429, "at_capacity") and "at capacity" in full.json()["detail"]
    assert tove.get("/api/runs").json() == [], "a refused run leaves no row behind"

    assert karin.post(f"/api/runs/{parked}/cancel").json() == {"ok": True}
    await_status(client, parked, "cancelled", karin.workspace_id)
    assert karin.get(f"/api/runs/{parked}/events").text.rstrip().endswith('data: {"status": "cancelled"}')
    assert tove.run_to("done", options={"n_leads": 3}), "the freed slot is usable at once"


def test_the_daily_allowance_is_per_workspace(serve):
    client = serve(hosted_config(runs_per_day=1))
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    karin.run_to("done", options={"n_leads": 3})
    spent = karin.post("/api/runs", json={"website": SITE})
    assert (spent.status_code, spent.json()["code"]) == (429, "daily_limit") and "1 runs" in spent.json()["detail"]
    assert sven.run_to("done", options={"n_leads": 3})


# ── the envelope: what the client asked for is what the run is given ─────────


def live_ctx(client: TestClient, run_id: str):
    """The live run's own ``Ctx`` — its wall clock and the meter that holds its ceiling."""
    live = client.app.state.runs._live[run_id]                       # noqa: SLF001 — no route exposes a live run
    return live.engine.handles[run_id].ctx


@pytest.mark.parametrize("asked, spends", [({"budget_eur": 0}, "budget_eur"), ({"max_minutes": 0}, "max_minutes")])
def test_a_ceiling_of_nothing_refuses_the_run_instead_of_spending_the_service_default(serve, asked, spends):
    """Measured before: ``budget_eur: 0`` was written on the run row as €0.00 and then read as "not
    given", so the run quietly got the service's default — up to €25 of the OPERATOR's own key — while
    the row it can read promised it nothing. Zero is an answer, not a silence."""
    client = serve(hosted_config())
    karin = join(client, KARIN)
    started = karin.post("/api/runs", json={"website": SITE, "options": asked})
    assert started.status_code == 200, started.text
    run_id = started.json()["run_id"]
    await_status(client, run_id, "failed", karin.workspace_id)
    run = karin.get(f"/api/runs/{run_id}").json()
    assert run["options"][spends] == 0.0 and run["result"] is None
    assert "ceiling" in run["error"] and "default" in run["error"], run["error"]
    kinds = [e["kind"] for e in client.app.state.workspaces.store_for(karin.workspace_id).events_after(run_id, 0)]
    assert kinds == ["error"], "nothing was fetched and nothing was paid for before it stopped"


def test_an_approval_that_lowers_the_ceilings_lowers_the_run_and_can_never_raise_it(serve):
    """Measured before: an approval's ``budget_eur``/``max_minutes`` were validated, clamped,
    answered ``ok: true`` — and then dropped. The run went on spending the ceiling the client had
    just been told was replaced."""
    client = serve(hosted_config())
    karin = join(client, KARIN)
    run_id = karin.run_to("awaiting_user", options={**PARKED, "budget_eur": 9.0, "max_minutes": 30.0})
    ctx = live_ctx(client, run_id)
    assert (ctx.llm.meter.budget_eur, ctx.max_minutes) == (9.0, 30.0)

    lowered = karin.post(f"/api/runs/{run_id}/approve",
                         json={"stage": "model", "options": {"budget_eur": 1.5, "max_minutes": 4.0}})
    assert lowered.json() == {"ok": True}
    wait_until(lambda: (ctx.llm.meter.budget_eur, ctx.max_minutes) == (1.5, 4.0))
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    wait_until(lambda: store.get_run(run_id)["options"]["budget_eur"] == 1.5)
    assert store.get_run(run_id)["options"]["max_minutes"] == 4.0, "the row says what the run now holds"

    runs = client.app.state.runs
    wait_until(lambda: runs.parked_stage(karin.workspace_id, run_id) == "plan")
    raised = karin.post(f"/api/runs/{run_id}/approve",
                        json={"stage": "plan", "options": {"budget_eur": 25.0, "max_minutes": 45.0}})
    assert raised.json() == {"ok": True}
    await_status(client, run_id, "done", karin.workspace_id)
    assert (ctx.llm.meter.budget_eur, ctx.max_minutes) == (1.5, 4.0), "an approval may lower a live ceiling, never lift it"


def test_a_run_closes_the_provider_client_that_held_the_clients_key(settings, store, monkeypatch):
    """``tenancy`` promises the key's holder "is dropped the moment its task ends". Dropping the last
    reference closes nothing: the sockets to the provider stayed half-alive, and the key stayed
    reachable inside them, until a garbage collection nobody schedules."""
    from phiuto import engine as engine_module
    from phiuto.offline import OfflineLLM

    closed: list[str] = []

    class Closing(OfflineLLM):
        async def aclose(self) -> None:
            closed.append("closed")

    monkeypatch.setattr(engine_module, "make_llm", lambda s, budget: Closing(s, budget))

    async def go() -> None:
        engine = engine_module.Engine(settings, store)
        run_id = engine.start(SITE, RunOptions(n_leads=1))
        await engine.handles[run_id].task

    asyncio.run(go())
    assert closed == ["closed"], "the run closes it, as it closes the fetch gateway"


class SlowToStop:
    """A run that does not unwind when it is cancelled — a Chromium page closing, a fetch in a worker thread."""

    release: asyncio.Event

    def __init__(self, settings: Settings, store: Store) -> None:
        self.s, self.store, self.handles = settings, store, {}

    def start(self, website: str, options: RunOptions) -> str:
        run_id = uuid.uuid4().hex[:12]
        self.store.create_run(run_id, website, options.model_dump())
        SlowToStop.release = asyncio.Event()

        async def body() -> None:
            try:
                await asyncio.sleep(3600)
            finally:
                try:
                    await asyncio.wait_for(asyncio.shield(SlowToStop.release.wait()), timeout=3.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass

        self.handles[run_id] = RunHandle(run_id=run_id, task=asyncio.create_task(body()))
        return run_id

    def cancel(self, run_id: str) -> bool:
        return self.handles[run_id].task.cancel()


def test_deleting_a_workspace_stops_its_runs_first_and_refuses_while_one_has_not_stopped(serve):
    client = serve(hosted_config())
    karin = join(client, KARIN)
    ws_id, run_id = karin.workspace_id, karin.run_to("awaiting_user", options=PARKED)
    ws_dir = client.app.state.workspaces.dir_for(ws_id)
    assert karin.delete("/api/workspace", json={"password": PASSWORD}).json() == {"ok": True}
    assert not ws_dir.exists() and client.app.state.runs.active() == 0 and run_id

    stuck = serve(hosted_config(), settings_=Settings(offline=True, data_dir=client.app.state.settings.data_dir / "other"),
                  engine_factory=SlowToStop)
    sven = join(stuck, SVEN, "Dalarna Mekan AB")
    sven_dir = stuck.app.state.workspaces.dir_for(sven.workspace_id)
    assert sven.post("/api/runs", json={"website": SITE}).status_code == 200
    runs = stuck.app.state.runs
    real = runs.delete_workspace
    runs.delete_workspace = lambda ws, grace_s=0.05, **kw: real(ws, grace_s, **kw)   # the route's 10 s grace, shortened
    refused = sven.delete("/api/workspace", json={"password": PASSWORD})
    assert (refused.status_code, refused.json()["code"]) == (429, "workspace_busy")
    assert "Nothing was deleted" in refused.json()["detail"] and sven_dir.is_dir()
    assert sven.get("/api/workspace").status_code == 200, "and the account is still there"
    stuck.portal.call(lambda: SlowToStop.release.set())               # let the run finish unwinding


def test_retention_is_swept_at_boot_when_hosted_and_never_in_local_mode(settings, tmp_path):
    long_ago = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat(timespec="seconds")

    def age(store: Store) -> None:
        store.create_run("e" * 12, f"https://{SITE}/", {"brief": "a brief that names someone"})
        store.update_run("e" * 12, status="done", result_json={"leads": [{"person": {"name": "Ingen Alls"}}]})
        store.put_payload("https://old.example/", "https://old.example/", 200, "text/html", "<p>an old page</p>")
        with store._lock:                                            # noqa: SLF001 — backdating is not something the API offers
            store._db.execute("UPDATE runs SET created_at=?", (long_ago,))
            store._db.execute("UPDATE payloads SET fetched_at=?", (long_ago,))
        store.close()

    with boot(settings, hosted_config()) as first:
        ws_id = join(first, KARIN).workspace_id
    age(Store(settings.data_dir / "ws" / ws_id / "phiuto.sqlite3"))
    with boot(settings, hosted_config()) as second:
        run = sign_in(second, KARIN).get(f"/api/runs/{'e' * 12}").json()
        assert (run["status"], run["result"], run["options"]) == ("done", None, {}), "the row stays, what it held is gone"
        store = second.app.state.workspaces.store_for(ws_id)
        assert store.get_payload("https://old.example/") is None

    local = Settings(offline=True, data_dir=tmp_path / "local", per_domain_interval_s=0.0)
    age(Store(local.db_path))
    with boot(local, Hosting()) as client:
        assert client.get(f"/api/runs/{'e' * 12}", headers=CSRF).json()["result"] is not None
        assert json.dumps(client.get("/api/runs").json()).count("e" * 12) == 1


def test_rotating_the_secret_signs_everyone_out_but_forgets_nobody_who_was_erased(settings):
    person, domain = "Karin Lindqvist-Testperson", "hallsta-verkstad.example"
    old, new = "dummy-" + "o" * 40, "dummy-" + "n" * 40
    with boot(settings, hosted_config(secret=old)) as first:
        karin = join(first, KARIN)
        ws_id = karin.workspace_id
        assert karin.post("/api/erase", json={"name": person, "domain": domain}).status_code == 200
        sven_ws = join(first, SVEN, "Dalarna Mekan AB").workspace_id

    with boot(settings, hosted_config(secret=new, previous_secrets=(old,))) as rotated:
        assert karin.__class__(rotated, karin.cookie).get("/api/runs").status_code == 401, "sessions are not carried over"
        stores = rotated.app.state.workspaces
        assert stores.store_for(ws_id).is_erased(person, domain), "the workspace she was erased in"
        assert stores.store_for(sven_ws).is_erased(person, domain), "and, through the global index, every other one"
        assert not stores.store_for(sven_ws).is_erased("Sven Fiktivsson", domain)


def test_the_sweep_keeps_running_after_boot(settings, monkeypatch):
    import phiuto.server as server

    monkeypatch.setattr(server, "SWEEP_EVERY_S", 0.02)              # "daily", for a test
    long_ago = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat(timespec="seconds")
    with boot(settings, hosted_config()) as client:
        ws_id = join(client, KARIN).workspace_id
        store = client.app.state.workspaces.store_for(ws_id)
        store.put_payload("https://old.example/", "https://old.example/", 200, "text/html", "<p>an old page</p>")
        with store._lock:                                            # noqa: SLF001
            store._db.execute("UPDATE payloads SET fetched_at=?", (long_ago,))
        expired = client.app.state.control.create_invite(workspace_name="Aldrig AB", ttl_hours=0)
        wait_until(lambda: store.get_payload("https://old.example/") is None)
        gone = "SELECT COUNT(*) FROM invites WHERE workspace_name='Aldrig AB'"
        wait_until(lambda: client.app.state.control._one(gone)[0] == 0)     # noqa: SLF001 — expired rows go too
        assert client.app.state.control.peek_invite(expired) is None


def test_a_local_server_clears_its_page_cache_and_keeps_every_run(settings):
    store = Store(settings.db_path)
    store.create_run("a" * 12, f"https://{SITE}/", {"brief": "industry"})
    store.update_run("a" * 12, status="done", result_json={"leads": [{"id": "l1"}]})
    store.write("UPDATE runs SET created_at='2020-01-01T00:00:00+00:00'")
    _backdate_payload(store, "https://old.example/")
    with boot(settings, Hosting()):
        wait_until(lambda: store.get_payload("https://old.example/") is None)
    assert store.get_run("a" * 12)["result"] == {"leads": [{"id": "l1"}]}
    store.close()


# ── one damaged workspace is that workspace's problem ────────────────────────


def _backdate_payload(store: Store, url: str) -> None:
    long_ago = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat(timespec="seconds")
    store.put_payload(url, url, 200, "text/html", "<p>an old page that names Ingen Alls</p>")
    with store._lock:                                                # noqa: SLF001 — backdating is not something the API offers
        store._db.execute("UPDATE payloads SET fetched_at=? WHERE url=?", (long_ago, url))


def test_one_unreadable_workspace_database_neither_stops_the_boot_nor_the_sweep_of_the_others(settings, caplog,
                                                                                              monkeypatch):
    """A bad restore, a root-owned file, disk damage: before, the boot reconcile raised on that one
    file and the service did not start for anybody; the sweep stopped at it, every day, and every
    workspace after it kept its person-bearing pages past retention."""
    import logging

    import phiuto.server as server

    with boot(settings, hosted_config()) as first:
        tenants = {join(first, KARIN).workspace_id: KARIN, join(first, SVEN, "Dalarna Mekan AB").workspace_id: SVEN}
    broken_id, healthy_id = sorted(tenants)                          # the walk is in id order: the broken one goes first
    broken = settings.data_dir / "ws" / broken_id / "phiuto.sqlite3"
    broken.parent.mkdir(parents=True, exist_ok=True)
    for leftover in (broken.with_name("phiuto.sqlite3-wal"), broken.with_name("phiuto.sqlite3-shm")):
        leftover.unlink(missing_ok=True)
    broken.write_bytes(b"this is not a database " * 200)
    healthy = Store(settings.data_dir / "ws" / healthy_id / "phiuto.sqlite3")
    _backdate_payload(healthy, "https://old.example/")
    healthy.create_run("a" * 12, f"https://{SITE}/", {})
    healthy.update_run("a" * 12, status="running")
    healthy.close()

    monkeypatch.setattr(server, "SWEEP_EVERY_S", 0.05)
    with caplog.at_level(logging.ERROR, logger="phiuto.tenancy"):
        with boot(settings, hosted_config()) as second:
            assert second.get("/healthz").json() == {"ok": True}, "the service started"
            neighbour = sign_in(second, tenants[healthy_id])
            assert neighbour.get(f"/api/runs/{'a' * 12}").json()["status"] == "interrupted", "reconciled past it"
            store = second.app.state.workspaces.store_for(healthy_id)
            # swept past it at boot — behind the open port (B1d, audit R9), so waited for, with a deadline
            wait_until(lambda: store.get_payload("https://old.example/") is None)
            _backdate_payload(store, "https://older.example/")
            wait_until(lambda: store.get_payload("https://older.example/") is None)     # …and again, every "day"
            assert neighbour.run_to("done", options={"n_leads": 3})
    logged = caplog.text
    assert f"workspace {broken_id} could not be opened (DatabaseError)" in logged
    assert logged.count(f"workspace {broken_id}") >= 3, "boot reconcile, boot sweep and a daily sweep each said so"
    assert healthy_id not in logged


def test_the_operator_commands_go_on_past_an_unreadable_workspace_and_say_which_one(settings):
    from phiuto.tenancy import Runs, Workspaces

    hosting = hosted_config()
    workspaces = Workspaces(settings, hosting)
    first, second = "0" * 12, "f" * 12
    workspaces.dir_for(first)
    (workspaces.dir_for(first) / "phiuto.sqlite3").write_bytes(b"this is not a database " * 200)
    _backdate_payload(workspaces.store_for(second), "https://old.example/")
    workspaces.close_all()
    failures: list[tuple[str, str]] = []
    swept = Runs(workspaces, settings, hosting).sweep_all(failures=failures)
    assert (swept["workspaces"], swept["payloads"], swept["failed"]) == (1, 1, 1)
    assert failures == [(first, "DatabaseError")]
    assert [ws_id for ws_id, _store in workspaces.each_store()] == [second]


# ── a run parked at its review, when others are waiting ──────────────────────


def test_a_run_parked_at_its_review_gives_its_slot_up_to_a_waiting_client_only_after_the_limit(serve):
    """Before, three clients who opened a run and left the review tab held every slot for up to 45
    minutes a pause, and a fourth client was refused all that time."""
    client = serve(hosted_config(max_runs_global=2))
    karin, sven = join(client, KARIN), join(client, SVEN, "Dalarna Mekan AB")
    tove = join(client, "tove@varmland-stal.example", "Värmland Stål AB")
    parked = {karin.workspace_id: karin.run_to("awaiting_user", options=PARKED),
              sven.workspace_id: sven.run_to("awaiting_user", options=PARKED)}
    runs = client.app.state.runs

    within = tove.post("/api/runs", json={"website": SITE})
    assert (within.status_code, within.json()["code"]) == (429, "at_capacity")
    assert sorted(runs.live_run_ids()) == sorted(parked.values()), "within the limit nobody is cut off"

    runs._parked_limit_s = 0.0                                       # noqa: SLF001 — "ten minutes later", for a test
    freeing = tove.post("/api/runs", json={"website": SITE})
    assert (freeing.status_code, freeing.json()["code"]) == (429, "at_capacity")
    assert "being freed" in freeing.json()["detail"] and freeing.headers["retry-after"] == "60"
    wait_until(lambda: runs.active() == 1)
    stopped = [(ws, run) for ws, run in parked.items() if run not in runs.live_run_ids()]
    assert len(stopped) == 1, "one slot for one waiting client: the other parked run is left alone"
    ws_id, run_id = stopped[0]
    await_status(client, run_id, "cancelled", ws_id)
    ledger = client.app.state.workspaces.store_for(ws_id).events_after(run_id, 0)
    assert any("waited at its review for more than" in e["message"] for e in ledger), "its client is told why"
    assert tove.run_to("done", options={"n_leads": 3}), "and the waiting client gets the slot"
    for other_ws, other_run in parked.items():
        if other_run != run_id:
            runs.cancel(other_ws, other_run)


# ── local mode: the terminal's run and the server share one database ─────────


def test_local_mode_leaves_alone_a_run_that_another_process_is_executing(settings):
    from phiuto import tenancy

    store = Store(settings.db_path)
    for run_id in ("e" * 12, "f" * 12):
        store.create_run(run_id, f"https://{SITE}/", {})
        store.update_run(run_id, status="running")
    store.close()
    held = tenancy.claim_run(settings.data_dir, "f" * 12)            # `python -m phiuto run` holds this one
    assert held is not None
    try:
        with boot(settings, Hosting()) as client:
            statuses = {run: client.get(f"/api/runs/{run}").json()["status"] for run in ("e" * 12, "f" * 12)}
            assert statuses == {"e" * 12: "interrupted", "f" * 12: "running"}
    finally:
        tenancy.release_run(settings.data_dir, "f" * 12, held)
    assert not (settings.data_dir / "run-locks" / ("f" * 12 + ".lock")).exists()
    with boot(settings, Hosting()) as client:                         # its process has gone: now it is closed
        assert client.get(f"/api/runs/{'f' * 12}").json()["status"] == "interrupted"

    # a claim file left by a process that died holds nothing, and is cleared
    (settings.data_dir / "run-locks" / ("d" * 12 + ".lock")).write_bytes(b"")
    assert tenancy.claimed_elsewhere(settings.data_dir, "d" * 12) is False
    assert not (settings.data_dir / "run-locks" / ("d" * 12 + ".lock")).exists()


def test_a_local_server_claims_its_own_runs_while_they_are_live(serve):
    from phiuto import tenancy

    client = serve()
    run_id = client.post("/api/runs", headers=CSRF, json={"website": SITE, "options": PARKED}).json()["run_id"]
    await_status(client, run_id, "awaiting_user")
    data_dir = client.app.state.settings.data_dir
    assert tenancy.claimed_elsewhere(data_dir, run_id), "a second server or the terminal would leave it alone"
    assert client.post(f"/api/runs/{run_id}/cancel", headers=CSRF).json() == {"ok": True}
    await_status(client, run_id, "cancelled")
    wait_until(lambda: not tenancy.claimed_elsewhere(data_dir, run_id))
    assert list((data_dir / "run-locks").iterdir()) == []


# ── a deleted workspace stays deleted ────────────────────────────────────────


def test_a_deleted_workspace_cannot_come_back_through_a_request_already_in_flight(serve):
    """A request whose session was read just before the delete, and which resumes after it, must not
    recreate the directory and start a run on the operator's key where no listing can reach it."""
    from starlette.requests import Request

    from phiuto.auth import Principal
    from phiuto.server import Problem, _store

    client = serve(hosted_config())
    karin = join(client, KARIN)
    ws_id = karin.workspace_id
    in_flight = Principal(user_id=client.app.state.control.get_user_by_email(KARIN).id, email=KARIN,
                          workspace_id=ws_id, workspace_name="Nordlys AB")
    assert karin.delete("/api/workspace", json={"password": PASSWORD}).json() == {"ok": True}
    ws_dir = client.app.state.settings.data_dir / "ws" / ws_id

    async def resume() -> None:
        client.app.state.runs.start(in_flight, SITE, RunOptions(n_leads=3), extras={})

    with pytest.raises(ValueError, match="not a workspace id"):
        client.portal.call(resume)
    with pytest.raises(Problem) as refused:                          # and a route answers as for a stale session
        _store(Request({"type": "http", "app": client.app, "headers": []}), in_flight)
    assert refused.value.status_code == 401
    for call in (client.app.state.workspaces.dir_for, client.app.state.workspaces.store_for):
        with pytest.raises(ValueError):
            call(ws_id)
    assert not ws_dir.exists() and ws_id not in client.app.state.workspaces.all_ids()


# ── an erasure does not stall the event loop's connection ────────────────────


def test_an_erasure_runs_on_its_own_connection_not_the_one_the_event_loop_uses(settings):
    """The cached Store's lock is what the loop takes for a live run's writes and its event stream;
    an erasure holding it for seconds on a large cache froze every tenant. Here that lock is held
    by someone else the whole time, and the erasure still completes."""
    import threading

    from phiuto.tenancy import Workspaces

    ws_id, person, domain = "a" * 12, "Karin Lindqvist-Testperson", "hallsta-verkstad.example"
    workspaces = Workspaces(settings, hosted_config())
    cached = workspaces.store_for(ws_id)
    holding, done = threading.Event(), threading.Event()

    def hold() -> None:
        with cached._lock:                                           # noqa: SLF001 — the lock the loop would wait on
            holding.set()
            done.wait(10)

    holder = threading.Thread(target=hold)
    holder.start()
    holding.wait(5)
    try:
        report = asyncio.run(asyncio.wait_for(workspaces.erase_person(ws_id, person, domain), timeout=5))
    finally:
        done.set()
        holder.join()
    assert report == {"runs_rewritten": 0, "people_removed": 0, "payloads_purged": 0}
    assert cached.is_erased(person, domain), "the cached connection sees the index the private one wrote"
    workspaces.close_all()
