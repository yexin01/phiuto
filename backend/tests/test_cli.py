"""The operator's command line (docs/adr/0011; spec §9): ``python -m phiuto admin …`` against a
temporary data dir, by calling ``main(argv)`` and reading what it printed.

Every command is run with the server stopped; the ones an operator needs while clients are signed in
are run again beside a live app on the same data dir. Nothing here starts uvicorn or an engine run."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import stat
import uuid
from pathlib import Path

import pytest

import phiuto.config as config
import phiuto.hosting as hosting_module
import phiuto.tenancy as tenancy
from phiuto.__main__ import main
from phiuto.config import REPO_ROOT, Settings
from phiuto.control import ControlPlane
from phiuto.hosting import TERMS_VERSION, HostingConfigError, load_hosting
from phiuto.store import Store
from phiuto.tenancy import open_tenancy
from tests.conftest import BASE_URL, PASSWORD, Tenant, canary_key, hosted_config, service_secret

KARIN = "karin@nordlys.example"
PERSON, PERSON_DOMAIN = "Karin Lindqvist-Testperson", "hallsta-verkstad.example"
PUBLIC_URL = "https://app.phiuto.example"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """The environment an operator's shell has, and ONLY that: whatever ``backend/.env`` or the
    developer's own shell holds is out of the picture."""
    values = {"PHIUTO_MODE": "hosted", "PHIUTO_SECRET": service_secret(), "PHIUTO_PUBLIC_URL": PUBLIC_URL,
              "PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_OFFLINE": "1", "OPENAI_API_KEY": canary_key()}
    monkeypatch.setattr(config, "load_env", lambda: dict(values))
    monkeypatch.setattr(hosting_module, "load_env", lambda: dict(values))
    return values


@pytest.fixture
def cli(env, capsys):
    def run(*argv: str) -> tuple[int, str, str]:
        code = main(list(argv))
        captured = capsys.readouterr()
        assert service_secret() not in captured.out + captured.err, "a command printed PHIUTO_SECRET"
        return code, captured.out, captured.err
    return run


def control_plane(tmp_path: Path) -> ControlPlane:
    return ControlPlane(tmp_path / "control.sqlite3", service_secret())


def token_in(out: str, kind: str) -> str:
    found = re.search(rf"^{re.escape(PUBLIC_URL)}/#/{kind}/(\S+)$", out, re.M)
    assert found, out
    return found.group(1)


def result_with(person: str, domain: str) -> dict:
    return {"leads": [{"company": {"name": "Hallsta Verkstad AB", "domain": domain}, "buying_group": [], "gaps": [],
                       "person": {"name": person, "title": "Inköpschef"}, "status": "qualifying"}], "rejected": []}


def test_an_invitation_is_a_link_the_client_can_really_sign_up_with(cli, tmp_path):
    code, out, _err = cli("admin", "invite", "--name", "Nordlys AB", "--ttl-hours", "2")
    assert code == 0 and "works once, for 2 hours" in out and "Phiuto sends no e-mail" in out
    control = control_plane(tmp_path)
    invite = control.peek_invite(token_in(out, "join"))
    assert invite is not None and invite.workspace_name == "Nordlys AB" and invite.workspace_id is None
    assert control.recent_audit()[0]["action"] == "invite.created" and control.recent_audit()[0]["actor"] == "operator"
    assert token_in(out, "join") not in json.dumps(control.recent_audit())

    ws = control.create_workspace("Dalarna Mekan AB")
    control.close()
    code, out, _err = cli("admin", "invite", "--workspace", ws.id)
    assert code == 0 and f"joins workspace {ws.id}" in out
    code, _out, err = cli("admin", "invite", "--workspace", "0" * 12)
    assert code == 1 and "There is no workspace" in err


def test_workspaces_can_be_listed_disabled_and_enabled(cli, tmp_path):
    assert "There are no workspaces yet" in cli("admin", "workspaces")[1]
    control = control_plane(tmp_path)
    ws = control.create_workspace("Nordlys AB")
    user = control.create_user(ws.id, KARIN, "scrypt$not-a-real-hash")
    token = control.create_session(user.id, 14)
    control.close()

    code, out, _err = cli("admin", "workspaces")
    assert code == 0 and ws.id in out and "Nordlys AB" in out and "1 user" in out and KARIN not in out
    assert KARIN in cli("admin", "workspaces", "--users")[1]

    code, out, _err = cli("admin", "disable", ws.id)
    assert code == 0 and "signed out" in out
    control = control_plane(tmp_path)
    assert control.get_workspace(ws.id).status == "disabled" and control.get_session(token) is None
    control.close()
    assert cli("admin", "enable", ws.id)[0] == 0
    control = control_plane(tmp_path)
    assert control.get_workspace(ws.id).active
    assert [row["action"] for row in control.recent_audit(ws.id)][:2] == ["workspace.enabled", "workspace.disabled"]
    control.close()
    code, _out, err = cli("admin", "disable", "f" * 12)
    assert code == 1 and "There is no workspace" in err


def test_a_reset_link_is_printed_for_an_account_and_refused_for_a_stranger(cli, tmp_path):
    control = control_plane(tmp_path)
    ws = control.create_workspace("Nordlys AB")
    user = control.create_user(ws.id, KARIN, "scrypt$not-a-real-hash")
    control.close()
    code, out, _err = cli("admin", "reset-link", KARIN.upper())
    assert code == 0 and "works once, for 24 hours" in out
    control = control_plane(tmp_path)
    assert control.peek_reset(token_in(out, "reset")).id == user.id
    control.close()
    code, out, err = cli("admin", "reset-link", "nobody@nordlys.example")
    assert code == 1 and out == "" and "no account" in err


def test_deleting_a_workspace_asks_for_its_id_and_removes_the_directory_and_the_accounts(cli, env, tmp_path, monkeypatch):
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    ws, keep = control.create_workspace("Nordlys AB"), control.create_workspace("Dalarna Mekan AB")
    control.create_user(ws.id, KARIN, "scrypt$not-a-real-hash")
    for one in (ws, keep):
        workspaces.store_for(one.id).create_run("a" * 12, "https://nordlys.example/", {})
        workspaces.store_for(one.id).update_run("a" * 12, status="done")
    workspaces.close_all()
    control.close()

    monkeypatch.setattr("builtins.input", lambda: "not the id")
    code, out, err = cli("admin", "delete", ws.id)
    assert code == 1 and "Type the workspace id" in out and "Nothing was deleted" in err
    assert (tmp_path / "ws" / ws.id).is_dir()

    monkeypatch.setattr("builtins.input", lambda: ws.id)
    code, out, _err = cli("admin", "delete", ws.id)
    assert code == 0 and "is deleted" in out
    assert not (tmp_path / "ws" / ws.id).exists() and (tmp_path / "ws" / keep.id).is_dir()
    control = control_plane(tmp_path)
    assert control.get_workspace(ws.id) is None and control.get_user_by_email(KARIN) is None
    assert control.get_workspace(keep.id) is not None
    assert control.recent_audit(ws.id)[0]["action"] == "workspace.deleted", "the record of the deletion stays"
    control.close()

    # a run marked in progress is somebody's work while the server runs: refused unless forced, and disabled meanwhile
    store = Store(tmp_path / "ws" / keep.id / "phiuto.sqlite3")
    store.update_run("a" * 12, status="running")
    store.close()
    code, _out, err = cli("admin", "delete", keep.id, "--yes")
    assert code == 1 and "marked in progress" in err and (tmp_path / "ws" / keep.id).is_dir()
    assert cli("admin", "delete", keep.id, "--yes", "--force")[0] == 0 and not (tmp_path / "ws" / keep.id).exists()
    assert cli("admin", "delete", keep.id, "--yes")[0] == 1


def test_erase_reaches_every_workspace_and_the_global_index(cli, env, tmp_path):
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    ids = [control.create_workspace(name).id for name in ("Nordlys AB", "Dalarna Mekan AB")]
    for ws_id in ids:
        store = workspaces.store_for(ws_id)
        store.create_run("a" * 12, "https://nordlys.example/", {})
        store.update_run("a" * 12, status="done", result_json=result_with(PERSON, PERSON_DOMAIN))
    workspaces.close_all()
    control.close()

    code, out, _err = cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)
    assert code == 0 and "Erased across 2 workspace(s): 2 stored run(s) rewritten" in out and "global erasure index" in out
    assert PERSON not in out and "Lindqvist" not in out, "the command does not repeat the name it was given"

    control, workspaces = open_tenancy(settings, load_hosting(env))
    for ws_id in ids:
        assert "Lindqvist" not in json.dumps(workspaces.store_for(ws_id).get_run("a" * 12), ensure_ascii=False)
    newcomer = control.create_workspace("Värmland Stål AB")       # a workspace that did not exist when she was erased
    assert workspaces.store_for(newcomer.id).is_erased(PERSON, PERSON_DOMAIN)
    audit = control.recent_audit()[0]
    assert audit["action"] == "person.erased" and "Lindqvist" not in json.dumps(audit)
    workspaces.close_all()
    control.close()
    assert cli("admin", "erase", "--name", " ", "--domain", PERSON_DOMAIN)[0] == 1

    # with no workspace at all the global index is still written
    empty = tmp_path / "empty"
    env["PHIUTO_DATA_DIR"] = str(empty)
    assert cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)[0] == 0
    control, workspaces = open_tenancy(Settings(offline=True, data_dir=empty), load_hosting(env))
    assert workspaces.store_for(control.create_workspace("Nordlys AB").id).is_erased(PERSON, PERSON_DOMAIN)
    workspaces.close_all()
    control.close()


def test_erase_says_that_the_stored_models_and_playbooks_were_searched_because_they_were(cli, env, tmp_path):
    """It printed "Not searched: … the playbooks derived from them" while ``erase_person_report``
    rewrote every stored Product Model and playbook version that named the person."""
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    ws = control.create_workspace("Nordlys AB")
    store = workspaces.store_for(ws.id)
    store.save_strategy("ck-nordlys", {"summary": f"Start with {PERSON}, who owns purchasing."}, status="approved")
    store.save_seller_model("ck-nordlys", {"seller_name": "Nordlys AB", "notes": f"{PERSON} buys for Hallsta."})
    store.save_strategy("ck-nordlys", {"summary": "Nobody in particular."})         # holds no name: not rewritten
    workspaces.close_all()
    control.close()

    code, out, _err = cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)
    assert code == 0 and "2 stored Product Model or playbook version(s) rewritten" in out, out
    assert "playbooks derived from them" not in out
    assert "Not searched: the sellers' own uploaded documents. Stored Product Models and playbooks were searched" in out
    assert PERSON not in out and "Lindqvist" not in out
    reopened = Store(tmp_path / "ws" / ws.id / "phiuto.sqlite3")
    stored = json.dumps(reopened.export_all(), ensure_ascii=False)
    assert "Lindqvist" not in stored and "Nobody in particular." in stored
    reopened.close()
    control = control_plane(tmp_path)
    audit = control.recent_audit()[0]
    assert audit["action"] == "person.erased" and audit["detail"]["versions_rewritten"] == 2
    control.close()


def _fingerprints(ws_dir: Path, identifiers: list[str]) -> Path:
    """Scrapling's adaptive store as a crawl leaves it — the rows ``Store._forget_adaptive``
    deletes by ``<company domain>:`` prefix (the same helper as ``tests/test_tenancy.py``)."""
    path = ws_dir / "adaptive.sqlite3"
    con = sqlite3.connect(str(path))
    con.execute("CREATE TABLE IF NOT EXISTS storage (identifier TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.executemany("INSERT OR REPLACE INTO storage(identifier,value) VALUES(?,'{}')", [(i,) for i in identifiers])
    con.commit()
    con.close()
    return path


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes a read-only file anyway")
def test_erase_does_not_report_an_erasure_that_left_fingerprints_behind_as_finished(cli, env, tmp_path):
    """``Workspaces.erase_person`` counts the company's layout fingerprints before and after and
    reports ``fingerprints_failed`` — a client or a data subject must never be told an erasure
    finished when part of it did not. The operator CLI called ``Store.erase_person_report``
    directly, which swallows every ``sqlite3.Error`` (``Store._forget_adaptive``), so a read-only,
    locked or damaged ``adaptive.sqlite3`` printed "Erased across N workspace(s)" and exited 0."""
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    stuck_id, clean_id = sorted(control.create_workspace(name).id for name in ("Nordlys AB", "Dalarna Mekan AB"))
    for ws_id in (stuck_id, clean_id):
        store = workspaces.store_for(ws_id)
        store.create_run("a" * 12, "https://nordlys.example/", {})
        store.update_run("a" * 12, status="done", result_json=result_with(PERSON, PERSON_DOMAIN))
    stuck = _fingerprints(workspaces.dir_for(stuck_id), [f"{PERSON_DOMAIN}:/om-oss", f"{PERSON_DOMAIN}:/team/karin"])
    clean = _fingerprints(workspaces.dir_for(clean_id), [f"{PERSON_DOMAIN}:/om-oss"])
    workspaces.close_all()
    control.close()

    stuck.chmod(0o400)
    try:
        code, out, err = cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)
    finally:
        stuck.chmod(0o600)
    assert code == 1, "an erasure that did not finish may not be read as success by a script"
    assert "Erased across 2 workspace(s): 2 stored run(s) rewritten" in out, out
    assert f"NOT finished in 1 workspace(s): {stuck_id} (2 row(s) left)" in out, out
    assert "layout fingerprint" in out and "is incomplete" in err and stuck_id in err, (out, err)
    assert clean_id not in err, "the workspace that finished is not named as a failure"
    assert PERSON not in out + err and "Lindqvist" not in out + err

    con = sqlite3.connect(str(stuck))
    assert con.execute("SELECT count(*) FROM storage").fetchone()[0] == 2, "the rows really are still there"
    con.close()
    con = sqlite3.connect(str(clean))
    assert con.execute("SELECT count(*) FROM storage").fetchone()[0] == 0, "the healthy workspace was still cleared"
    con.close()
    control = control_plane(tmp_path)
    audit = control.recent_audit()[0]
    assert audit["action"] == "person.erased" and audit["detail"]["fingerprints_failed"] == 2
    assert "Lindqvist" not in json.dumps(audit, ensure_ascii=False)
    control.close()


def test_erase_stays_silent_about_fingerprints_when_they_really_went(cli, env, tmp_path):
    """The counts an operator reads are the ones the report has always carried; the fingerprint
    line appears only when there is a shortfall to report (``tenancy._fingerprint_note``)."""
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    ws_id = control.create_workspace("Nordlys AB").id
    adaptive = _fingerprints(workspaces.dir_for(ws_id), [f"{PERSON_DOMAIN}:/om-oss", "ostgota-gjuteri.example:/om-oss"])
    workspaces.close_all()
    control.close()

    code, out, err = cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)
    assert code == 0 and err == "" and "NOT finished" not in out and "fingerprint" not in out, (out, err)
    con = sqlite3.connect(str(adaptive))
    assert [r[0] for r in con.execute("SELECT identifier FROM storage")] == ["ostgota-gjuteri.example:/om-oss"]
    con.close()
    control = control_plane(tmp_path)
    assert "fingerprints_failed" not in control.recent_audit()[0]["detail"]
    control.close()


def test_the_operator_can_see_a_suppression_and_lift_it(cli, env, tmp_path):
    """The global index records WHICH workspace filed a suppression — a departure from
    ``identity/12:349`` that is only paid for by the operator being able to see the entry and lift
    it (``ControlPlane.add_erasure_hash``). Until these two commands existed nothing called
    ``list_erasures`` or ``remove_erasure_hash``, so the attribution bought nothing."""
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    asker = control.create_workspace("Nordlys AB")
    bystander = control.create_workspace("Dalarna Mekan AB")
    store = workspaces.store_for(asker.id)
    store.erase_person_report(PERSON, PERSON_DOMAIN)        # a client's own request, filed in their workspace
    person = store.person_hash(PERSON, PERSON_DOMAIN)
    workspaces.close_all()
    control.close()

    code, out, _err = cli("admin", "erasures")
    assert code == 0 and person in out and asker.id in out
    assert PERSON not in out and "Lindqvist" not in out, "a peppered hash names nobody, and neither does the listing"
    assert person in cli("admin", "erasures", "--workspace", asker.id)[1]
    assert person not in cli("admin", "erasures", "--workspace", bystander.id)[1], "scoped to the workspace that asked"

    code, out, _err = cli("admin", "unerase", person)
    assert code == 0 and asker.id in out and person in out
    control, workspaces = open_tenancy(settings, load_hosting(env))
    assert not workspaces.store_for(bystander.id).is_erased(PERSON, PERSON_DOMAIN), \
        "collection is unblocked in the workspace that never asked — the harm the attribution is there for"
    assert workspaces.store_for(asker.id).is_erased(PERSON, PERSON_DOMAIN), \
        "the workspace that asked keeps its own erasure: nothing tombstoned comes back"
    assert control.recent_audit(asker.id)[0]["action"] == "erasure.removed"
    assert control.list_erasures() == []
    workspaces.close_all()
    control.close()

    code, out, err = cli("admin", "unerase", person)
    assert code == 1 and "not in the global erasure index" in err, "lifting nothing is said, not reported as done"
    assert "nothing in the global erasure index" in cli("admin", "erasures")[1]


def test_unerase_takes_a_hash_in_any_case_and_says_when_it_is_not_a_hash_at_all(cli, env, tmp_path):
    """``remove_erasure_hash`` matches ``hash=?`` exactly, so a hash retyped in upper case, or with
    a stray character, used to be answered "is not in the global erasure index" — which reads as
    "this suppression does not exist". That sentence has to keep meaning only what it says."""
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    asker = control.create_workspace("Nordlys AB")
    store = workspaces.store_for(asker.id)
    store.erase_person_report(PERSON, PERSON_DOMAIN)
    person = store.person_hash(PERSON, PERSON_DOMAIN)
    workspaces.close_all()
    control.close()

    mistyped = "g" + person[1:]                     # 64 characters, one of them not hexadecimal
    for typed in (person[:-1], person + "0", "  ", "not a hash", mistyped):
        code, out, err = cli("admin", "unerase", typed)
        assert code == 1 and "64 hexadecimal" in err, (typed, err)
        assert "not in the global erasure index" not in err, (typed, err)
    control = control_plane(tmp_path)
    assert control.is_erased_hash(person), "nothing was lifted by a hash that could not be read"
    control.close()

    code, out, _err = cli("admin", "unerase", f"  {person.upper()}  ")
    assert code == 0 and "is lifted" in out and asker.id in out
    control = control_plane(tmp_path)
    assert not control.is_erased_hash(person) and control.list_erasures() == []
    control.close()


def test_the_erasure_index_commands_say_that_local_mode_has_no_such_index(cli, env, tmp_path):
    """Local mode has no control plane, so no shared index and nothing to attribute or lift
    (``open_tenancy``). The commands say which mode they belong to rather than printing nothing."""
    env["PHIUTO_MODE"] = "local"
    for argv in (("admin", "erasures"), ("admin", "unerase", "0" * 64)):
        code, _out, err = cli(*argv)
        assert code == 1 and "hosted mode" in err, err


def test_sweep_and_backup(cli, env, tmp_path):
    settings = Settings(offline=True, data_dir=tmp_path / "data")
    env["PHIUTO_DATA_DIR"] = str(settings.data_dir)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    ws = control.create_workspace("Nordlys AB")
    store = workspaces.store_for(ws.id)
    store.create_run("a" * 12, "https://nordlys.example/", {})
    store.update_run("a" * 12, status="done", result_json=result_with(PERSON, PERSON_DOMAIN))
    with store._lock:                                                # noqa: SLF001 — backdating is not something the API offers
        store._db.execute("UPDATE runs SET created_at='2020-01-01T00:00:00+00:00'")
    workspaces.close_all()
    control.close()

    dest = tmp_path / "backup"
    code, out, _err = cli("admin", "backup", str(dest))
    assert code == 0 and "Backed up 2 database(s)" in out and "integrity check" in out
    copies = [dest / "control.sqlite3", dest / "ws" / ws.id / "phiuto.sqlite3"]
    for copy in copies:
        assert stat.S_IMODE(copy.stat().st_mode) == 0o600, copy
        con = sqlite3.connect(str(copy))
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.close()
    assert stat.S_IMODE(dest.stat().st_mode) == 0o700
    con = sqlite3.connect(str(copies[1]))
    assert con.execute("SELECT COUNT(*) FROM runs WHERE result_json IS NOT NULL").fetchone()[0] == 1
    con.close()

    code, out, _err = cli("admin", "sweep")
    assert code == 0 and "1 workspace(s)" in out and "1 run(s) older than 180 days emptied" in out
    assert Store(settings.data_dir / "ws" / ws.id / "phiuto.sqlite3").get_run("a" * 12)["result"] is None


def test_erase_sweep_and_backup_go_on_past_an_unreadable_workspace_and_exit_1_naming_it(cli, env, tmp_path):
    """Before, the first damaged file stopped the walk: an erasure then missed every workspace after it."""
    settings = Settings(offline=True, data_dir=tmp_path)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    broken_id, healthy_id = sorted(control.create_workspace(name).id for name in ("Nordlys AB", "Dalarna Mekan AB"))
    store = workspaces.store_for(healthy_id)
    store.create_run("a" * 12, "https://nordlys.example/", {})
    store.update_run("a" * 12, status="done", result_json=result_with(PERSON, PERSON_DOMAIN))
    workspaces.close_all()
    control.close()
    (tmp_path / "ws" / broken_id).mkdir(parents=True, exist_ok=True)
    (tmp_path / "ws" / broken_id / "phiuto.sqlite3").write_bytes(b"this is not a database " * 200)

    code, out, err = cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)
    assert code == 1 and "Erased across 1 workspace(s): 1 stored run(s) rewritten" in out, (out, err)
    assert f"{broken_id} (DatabaseError)" in err and "Every other workspace was done" in err and PERSON not in err
    assert "Lindqvist" not in json.dumps(Store(tmp_path / "ws" / healthy_id / "phiuto.sqlite3").get_run("a" * 12),
                                         ensure_ascii=False)
    code, out, err = cli("admin", "sweep")
    assert code == 1 and "over 1 workspace(s)" in out and broken_id in err
    code, out, err = cli("admin", "backup", str(tmp_path / "bk"))
    assert code == 1 and broken_id in err and (tmp_path / "bk" / "ws" / healthy_id / "phiuto.sqlite3").is_file()


def test_the_commands_work_beside_a_running_server(cli, env, tmp_path, serve):
    client = serve(hosted_config(public_url=BASE_URL), settings_=Settings(offline=True, data_dir=tmp_path))
    env["PHIUTO_PUBLIC_URL"] = BASE_URL
    code, out, _err = cli("admin", "invite", "--name", "Nordlys AB")
    assert code == 0
    invite = re.search(r"/#/join/(\S+)$", out, re.M).group(1)
    karin = Tenant(client)
    signed = karin.post("/api/auth/signup", json={"email": KARIN, "password": PASSWORD, "invite": invite, "accept_terms": True})
    assert signed.status_code == 200, "an invitation minted by the CLI is accepted by the running server"
    karin.adopt(signed)
    ws_id = karin.workspace_id
    assert ws_id in cli("admin", "workspaces")[1]

    assert cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)[0] == 0
    assert client.app.state.workspaces.store_for(ws_id).is_erased(PERSON, PERSON_DOMAIN), "the server sees it at once"
    assert cli("admin", "sweep")[0] == 0 and cli("admin", "backup", str(tmp_path / "bk"))[0] == 0

    code, out, _err = cli("admin", "reset-link", KARIN)
    reset = re.search(r"/#/reset/(\S+)$", out, re.M).group(1)
    assert Tenant(client).post("/api/auth/reset", json={"token": reset, "password": "ett nytt lösenord"}).status_code == 200

    assert cli("admin", "disable", ws_id)[0] == 0
    assert karin.get("/api/runs").status_code == 401, "disabling signs the members out of the running server"


def test_a_misconfigured_hosted_mode_exits_2_with_the_reason_and_starts_nothing(cli, env, monkeypatch):
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: pytest.fail("uvicorn was started"))
    env["PHIUTO_SECRET"] = "too short"
    for argv in (["serve"], [], ["admin", "workspaces"], ["run", "nordlys.example"]):
        code, out, err = cli(*argv)
        assert code == 2 and "Hosted mode cannot start" in err and "PHIUTO_SECRET" in err, argv
        assert "too short" not in out + err
    env["PHIUTO_SECRET"] = service_secret()
    # hosted mode now REQUIRES the operator's key (docs/adr/0013); this value is deliberately not
    # key-shaped, so it is still a misconfiguration — just a different one than before the pivot
    env["OPENAI_API_KEY"] = "held by the operator"
    code, _out, err = cli("serve")
    assert code == 2 and "does not look like an OpenAI API key" in err and "held by the operator" not in err


def test_serving_hosted_runs_uvicorn_behind_a_proxy_and_the_run_command_is_refused(cli, env, monkeypatch):
    import uvicorn

    calls: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))
    # B1d (audit boot-02): the proxy trust is Hosting's one reading of the operator's environment, handed to uvicorn
    # as it is — never a second reading of os.environ; and no limit_concurrency (Guards caps, audit G1)
    env["FORWARDED_ALLOW_IPS"] = "172.30.0.0/24"
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "*")
    code, out, _err = cli("serve", "--host", "0.0.0.0", "--port", "8080")
    assert code == 0 and PUBLIC_URL in out and "by invitation" in out
    assert calls == [(("phiuto.server:app",), {"host": "0.0.0.0", "port": 8080, "log_level": "warning", "proxy_headers": True,
                                               "forwarded_allow_ips": "172.30.0.0/24", "access_log": False,
                                               "timeout_graceful_shutdown": 25, "workers": 1,
                                               "timeout_keep_alive": 5})]
    env.pop("FORWARDED_ALLOW_IPS")
    cli("serve")
    assert calls[-1][1]["forwarded_allow_ips"] == "127.0.0.1", "uvicorn's own default, unset — as fly.toml documents"

    code, _out, err = cli("run", "nordlys.example")
    assert code == 2 and "local demo" in err


def test_local_mode_serves_as_it_always_did_and_has_no_account_commands(cli, env, monkeypatch):
    import uvicorn

    calls: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))
    env.pop("PHIUTO_MODE")
    assert cli()[0] == 0 and cli("serve", "--port", "9001")[0] == 0
    local = {"host": "127.0.0.1", "log_level": "warning", "workers": 1}
    assert calls == [(("phiuto.server:app",), {**local, "port": 8000}),
                     (("phiuto.server:app",), {**local, "port": 9001})]
    for argv in (["admin", "invite", "--name", "x"], ["admin", "workspaces"], ["admin", "reset-link", KARIN],
                 ["admin", "disable", "a" * 12], ["admin", "delete", "a" * 12, "--yes"]):
        code, _out, err = cli(*argv)
        assert code == 2 and "hosted mode only" in err, argv
    # the three that are about data rather than accounts work on the local database too
    Store(Path(env["PHIUTO_DATA_DIR"]) / "phiuto.sqlite3").close()
    assert cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)[0] == 0
    assert Store(Path(env["PHIUTO_DATA_DIR"]) / "phiuto.sqlite3").is_erased(PERSON, PERSON_DOMAIN)
    assert cli("admin", "sweep")[0] == 0
    code, out, _err = cli("admin", "backup", str(Path(env["PHIUTO_DATA_DIR"]) / "bk"))
    assert code == 0 and "Backed up 1 database(s)" in out


# ── the process an internet-facing server runs as (B1c; Ruling 18 REVISED (4)) ─


def test_every_server_runs_as_one_process_whatever_worker_count_the_platform_injects(cli, env, monkeypatch):
    """uvicorn reads WEB_CONCURRENCY as its default worker count. The daily € gate, the run slots, the per-address
    buckets and the live runs are one process's memory: two workers would each keep a ceiling of their own. So both
    calls pass ``workers=1`` — and say so when the platform set something else, rather than refuse to boot on it."""
    import uvicorn

    calls: list[dict] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append(k))
    monkeypatch.delenv("FORWARDED_ALLOW_IPS", raising=False)
    monkeypatch.setenv("WEB_CONCURRENCY", "4")
    code, _out, err = cli("serve")                                          # hosted: internet-facing
    assert code == 0 and calls[-1]["workers"] == 1 and "WEB_CONCURRENCY" in err and "one process" in err
    # the concurrency cap is Guards' now (Hosting.limit_concurrency; audit G1): uvicorn's refused the health probe too
    assert "limit_concurrency" not in calls[-1] and calls[-1]["timeout_keep_alive"] == 5
    # uvicorn's own reading, with WEB_CONCURRENCY=4 still set. No log_config and no log_level: building a Config
    # configures logging process-wide, which would reach every later test's loggers
    assert uvicorn.Config("phiuto.server:app", workers=calls[-1]["workers"], log_config=None).workers == 1
    env.pop("PHIUTO_MODE")
    code, _out, err = cli("serve")                                          # local
    assert code == 0 and calls[-1]["workers"] == 1 and "WEB_CONCURRENCY" in err
    assert "limit_concurrency" not in calls[-1] and "timeout_keep_alive" not in calls[-1]
    for quiet in ("1", " 1 ", ""):
        monkeypatch.setenv("WEB_CONCURRENCY", quiet)
        assert "WEB_CONCURRENCY" not in cli("serve")[2], quiet
    monkeypatch.delenv("WEB_CONCURRENCY")
    assert "WEB_CONCURRENCY" not in cli("serve")[2]


PUBLIC = {"PHIUTO_MODE": "public", "PHIUTO_CLIENT_ORIGIN": "https://phiuto.example", "PHIUTO_MAX_DAILY_SPEND_EUR": "40",
          "FORWARDED_ALLOW_IPS": "172.28.0.0/24"}         # B1d, audit boot-02: the reverse proxy is named, offline too


@pytest.fixture
def public_env(env):
    """The operator's shell for a PUBLIC server, on offline fixtures — so the browser, egress and contact gates and
    the metadata tripwire are exempt, as on the smoke-test image."""
    env.update(PUBLIC)
    return env


def test_serving_public_mode_turns_on_the_one_line_per_scout(cli, public_env, monkeypatch):
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    scouts = logging.getLogger("phiuto.scouts")
    before = scouts.level
    try:
        scouts.setLevel(logging.NOTSET)
        assert cli("serve")[0] == 0 and scouts.level == logging.INFO
    finally:
        scouts.setLevel(before)


def test_an_operator_deletion_writes_its_scout_deleted_line_to_the_commands_output(cli, public_env, tmp_path, caplog):
    """B1d review M-1: the ``scout_deleted`` line (``tenancy.finish_scout_removal``) was dropped on every CLI path —
    the scouts log is raised to INFO by ``serve`` alone, so a takedown, a reapplication or a sweep logged nothing
    outside control.sqlite3. ``admin`` in public mode raises it too; the line goes to the command's own output."""
    scouts = logging.getLogger("phiuto.scouts")
    before = scouts.level
    ((_token, run_id, ws_id),) = _scouts(tmp_path, public_env)
    try:
        scouts.setLevel(logging.NOTSET)
        assert cli("admin", "delete-scout", run_id)[0] == 0
    finally:
        scouts.setLevel(before)
    lines = [r.getMessage() for r in caplog.records if r.name == "phiuto.scouts"]
    assert lines == [f"scout_deleted run={run_id} workspace={ws_id} reason=takedown"]


# ── the operator's public-mode commands: takedown, reapply after a restore, status (B1c; Ruling 39, 66) ──


def _scouts(data_dir: Path, env: dict, count: int = 1, *, status: str = "done") -> list[tuple[str, str, str]]:
    """``count`` anonymous scouts as a public server leaves them: ``(token, run_id, workspace_id)`` each."""
    control, workspaces = open_tenancy(Settings(offline=True, data_dir=data_dir), load_hosting(env))
    made = []
    for _ in range(count):
        ws_id, run_id = workspaces.unused_id(), uuid.uuid4().hex[:12]
        store = workspaces.store_for(ws_id)
        store.create_run(run_id, "https://nordlys.example/", {})
        store.update_run(run_id, status=status)
        token, _delete = control.add_public_run(run_id, ws_id)
        made.append((token, run_id, ws_id))
    workspaces.close_all()
    control.close()
    return made


def _deletion_rows(data_dir: Path, ws_id: str) -> list[tuple]:
    control = control_plane(data_dir)
    try:
        return [(a["actor"], a["action"], a["detail"]) for a in control.recent_audit(ws_id)]
    finally:
        control.close()


def test_a_scout_is_taken_down_by_its_link_its_token_or_its_run_id(cli, public_env, tmp_path):
    made = _scouts(tmp_path, public_env, 3)
    (t1, _r1, _w1), (t2, _r2, _w2), (_t3, r3, _w3) = made
    for given, (token, run_id, ws_id) in zip((f"https://phiuto.example/scout/run#{t1}", f"  {t2}  ", r3), made):
        code, out, err = cli("admin", "delete-scout", given)
        assert code == 0 and f"Scout {run_id} is taken down" in out and "reapply-deletions" in out, (out, err)
        assert token not in out + err, "the command never prints a working link back"
        assert not (tmp_path / "ws" / ws_id).exists()
        control = control_plane(tmp_path)
        assert control.public_run(token) is None
        control.close()
        assert _deletion_rows(tmp_path, ws_id) == [("operator", "public_run.deleted",
                                                    {"run_id": run_id, "reason": "takedown"})]
    code, out, _err = cli("admin", "delete-scout", r3)                      # idempotent: done is done
    assert code == 0 and f"Scout {r3} was already deleted" in out and "Nothing was changed" in out
    code, _out, err = cli("admin", "delete-scout", t1)                      # a token of a deleted scout opens nothing
    assert code == 1 and "There is no scout" in err
    control = control_plane(tmp_path)
    assert len(control.public_deletions_since("2000-01-01")) == 3, "each deletion recorded once"
    control.close()


def test_a_takedown_of_nothing_or_of_something_that_is_not_an_id_exits_1_and_says_why(cli, public_env, tmp_path):
    _scouts(tmp_path, public_env)
    for unknown in (uuid.uuid4().hex, "abcdef012345"):
        code, out, err = cli("admin", "delete-scout", unknown)
        assert code == 1 and out == "" and "There is no scout" in err, unknown
    for nonsense in ("nonsense", "a" * 31, "g" * 32, "https://phiuto.example/scout/run#", "' OR 1=1 --"):
        code, _out, err = cli("admin", "delete-scout", nonsense)
        assert code == 1 and "32 hexadecimal characters" in err and "12" in err, nonsense
        assert nonsense not in err, "what the operator typed is not echoed"


def test_a_scout_marked_in_progress_is_left_to_the_server_unless_forced(cli, public_env, tmp_path):
    ((token, run_id, ws_id),) = _scouts(tmp_path, public_env, status="running")
    code, _out, err = cli("admin", "delete-scout", token)
    assert code == 1 and "marked in progress" in err and "--force" in err and "Nothing was deleted" in err
    assert (tmp_path / "ws" / ws_id).is_dir() and _deletion_rows(tmp_path, ws_id) == []
    control = control_plane(tmp_path)
    assert control.public_run(token) == (run_id, ws_id)
    control.close()
    assert cli("admin", "delete-scout", token, "--force")[0] == 0 and not (tmp_path / "ws" / ws_id).exists()


def test_the_public_commands_need_an_internet_facing_control_plane(cli, env):
    env.pop("PHIUTO_MODE")
    code, _out, err = cli("admin", "status")
    assert code == 2 and "hosted and public mode only" in err
    # B1d (audit R5): the two that remove anonymous scouts are public mode's only — a hosted server has none
    for mode in ("local", "hosted"):
        env["PHIUTO_MODE"] = mode
        for argv in (["admin", "delete-scout", "a" * 12], ["admin", "reapply-deletions", "--since", "2026-01-01"]):
            code, _out, err = cli(*argv)
            assert code == 2 and "anonymous scouts" in err and "public mode only" in err, (mode, argv)


def _restore(backup: Path, data_dir: Path) -> None:
    """DEPLOY.md "Restore": the live databases replaced by the backup's (the live control plane was copied aside
    first, as the pre-restore evidence)."""
    for suffix in ("", "-wal", "-shm"):
        (data_dir / f"control.sqlite3{suffix}").unlink(missing_ok=True)
    shutil.copy2(backup / "control.sqlite3", data_dir / "control.sqlite3")
    for db in (backup / "ws").glob("*/phiuto.sqlite3"):
        target = data_dir / "ws" / db.parent.name
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(db, target / "phiuto.sqlite3")


def test_deletions_a_restore_undid_are_applied_again_from_the_pre_restore_audit(cli, public_env, tmp_path):
    data = tmp_path / "data"
    public_env["PHIUTO_DATA_DIR"] = str(data)
    (ta, ra, wa), (tb, rb, wb), (tc, rc, wc) = _scouts(data, public_env, 3)
    assert cli("admin", "backup", str(tmp_path / "nightly"))[0] == 0
    assert cli("admin", "delete-scout", ra)[0] == 0                                   # a takedown after the backup
    control, workspaces = open_tenancy(Settings(offline=True, data_dir=data), load_hosting(public_env))
    workspaces.retire(wb)
    tenancy.finish_scout_removal(workspaces, control, wb, rb, reason="owner")        # its owner's delete, likewise
    workspaces.close_all()
    control.close()
    assert cli("admin", "backup", str(tmp_path / "pre-restore"))[0] == 0              # the live file, copied aside
    _restore(tmp_path / "nightly", data)
    control = control_plane(data)
    assert control.public_run(ta) == (ra, wa) and control.public_run(tb) == (rb, wb), "the restore brought them back"
    control.close()

    code, out, _err = cli("admin", "reapply-deletions", "--since", "2000-01-01")
    assert code == 0 and "0 deleted again" in out and "--from" in out, "the restored audit table knows nothing of them"
    pre = str(tmp_path / "pre-restore" / "control.sqlite3")
    code, out, err = cli("admin", "reapply-deletions", "--since", "2000-01-01", "--from", pre)
    assert code == 0 and "2 deleted again" in out and "0 already gone" in out, (out, err)
    control = control_plane(data)
    for token, ws_id in ((ta, wa), (tb, wb)):
        assert control.public_run(token) is None and not (data / "ws" / ws_id).exists()
    assert control.public_run(tc) == (rc, wc) and (data / "ws" / wc).is_dir(), "a scout nobody deleted stays"
    control.close()
    for run_id, ws_id in ((ra, wa), (rb, wb)):
        assert _deletion_rows(data, ws_id)[0] == ("operator", "public_run.deleted",
                                                  {"run_id": run_id, "reason": "reapplied"})
    code, out, _err = cli("admin", "reapply-deletions", "--since", "2000-01-01", "--from", pre)
    assert code == 0 and "0 deleted again" in out and "2 already gone" in out, "idempotent"
    for token in (ta, tb, tc):
        assert token not in out


def test_reapply_takes_only_the_deletions_since_the_moment_it_is_given(cli, public_env, tmp_path):
    data = tmp_path / "data"
    public_env["PHIUTO_DATA_DIR"] = str(data)
    (ta, ra, wa), (tb, rb, wb) = _scouts(data, public_env, 2)
    assert cli("admin", "backup", str(tmp_path / "nightly"))[0] == 0
    assert cli("admin", "delete-scout", ra)[0] == 0 and cli("admin", "delete-scout", rb)[0] == 0
    assert cli("admin", "backup", str(tmp_path / "pre-restore"))[0] == 0
    pre = tmp_path / "pre-restore" / "control.sqlite3"
    con = sqlite3.connect(str(pre))
    con.execute("UPDATE audit SET ts='2000-01-05T00:00:00+00:00' WHERE detail_json LIKE ?", (f"%{ra}%",))
    con.commit()
    con.close()
    _restore(tmp_path / "nightly", data)
    code, out, _err = cli("admin", "reapply-deletions", "--since", "2000-02-01", "--from", str(pre))
    assert code == 0 and "1 deleted again" in out
    control = control_plane(data)
    assert control.public_run(ta) == (ra, wa) and control.public_run(tb) is None, "only what was deleted since"
    control.close()
    later = cli("admin", "reapply-deletions", "--since", "2999-01-01", "--from", str(pre))[1]
    assert later.count("0 deleted again") == 1


def test_reapply_refuses_a_moment_or_a_file_it_cannot_read(cli, public_env, tmp_path):
    code, _out, err = cli("admin", "reapply-deletions", "--since", "last tuesday")
    assert code == 1 and "ISO" in err
    code, _out, err = cli("admin", "reapply-deletions", "--since", "2026-01-01",
                          "--from", str(tmp_path / "missing.sqlite3"))
    assert code == 1 and "could not be read" in err


def test_status_shows_the_days_spend_what_is_in_progress_and_what_is_stored(cli, public_env, tmp_path):
    (t1, r1, _w1), (t2, r2, _w2) = _scouts(tmp_path, public_env, 2)
    ((t3, r3, _w3),) = _scouts(tmp_path, public_env, status="running")
    control = control_plane(tmp_path)
    for run_id, settled in ((r1, 1.5), (r2, 0.75), (r3, None)):
        control.reserve_spend(run_id, 4.0)
        if settled is not None:
            control.settle_spend(run_id, settled)
    control.close()
    code, out, err = cli("admin", "status")
    assert code == 0 and err == "", err
    assert "€6.25 of the €40.00 ceiling" in out and "€4.00 reserved by 1 unsettled scout" in out
    assert "€2.25 settled by 2 scouts" in out and "1 run marked in progress" in out
    assert "3 stored" in out and "deleted 30 days after it started" in out
    assert "Refusals" in out and "not shown" in out and "cannot read" in out
    for token in (t1, t2, t3):
        assert token not in out


NUMBERS = ("  Daily ceiling   €4000.00 a UTC day (PHIUTO_MAX_DAILY_SPEND_EUR)",
           "  Per scout       €4.00 budget, 20 minutes at most",
           "  Per visitor     €1000.00 of the day (a 0.25 share), 1 scout at a time, 3 starts an hour, 20 a day",
           "  Run slots       3 scouts at once",
           "  Requests        200 inside the app at once, up to 100 of them event streams (PHIUTO_LIMIT_CONCURRENCY)",
           "  Retention       scouts 30 days, cached pages 2 days",
           "  Storage         new scouts refused past 5000 stored or under 512 MB free")


def test_serve_and_status_say_the_numbers_a_public_server_runs_on(cli, public_env, monkeypatch):
    """B1d (audit boot-06): every money and abuse number, as the server will use it, in the boot banner and in
    ``admin status`` — an echo is what catches 4000 typed for 40."""
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    public_env.update({"PHIUTO_MAX_DAILY_SPEND_EUR": "4000", "PHIUTO_RUNS_PER_IP_HOUR": "3"})
    code, banner, _err = cli("serve")
    assert code == 0
    code, status, err = cli("admin", "status")
    assert code == 0 and err == ""
    for out in (banner, status):
        for line in NUMBERS:
            assert line in out.splitlines(), (line, out)


def test_a_live_public_configuration_drives_the_operator_commands_and_the_register_sync(cli, public_env, monkeypatch):
    """T-09: every public test here ran on offline fixtures, where the browser, egress and contact gates and the
    metadata tripwire stand aside. The operator's real configuration: ``admin status`` boots through every gate and
    dials the tripwire once; the register-sync sidecar names itself with the checked contact, in ASCII, and never
    with ``PHIUTO_USER_AGENT`` (boot-04); ``serve`` prints what the crawler sends; and a host whose egress firewall
    is not in force refuses even the operator's commands."""
    import uvicorn

    from phiuto import __version__
    from phiuto.registers_se import sync_user_agent

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    public_env.pop("PHIUTO_OFFLINE")
    public_env.update({"PHIUTO_CHROMIUM_SANDBOX": "1", "PHIUTO_EGRESS_FIREWALL": "attested",
                       "PHIUTO_CONTACT_URL": "https://phiuto.example/bot",
                       "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy",
                       "PHIUTO_USER_AGENT": "Acme/2.0 (+https://acme.example; respects robots.txt)",
                       "PHIUTO_CONTACT": "https://acme.example/unchecked"})
    dials: list[int] = []
    monkeypatch.setattr(hosting_module, "metadata_reachable", lambda: bool(dials.append(1)))
    code, out, err = cli("admin", "status")
    assert (code, err) == (0, "") and "public mode" in out and dials == [1]
    assert sync_user_agent() == f"Phiuto/{__version__} (open-data client; https://phiuto.example/bot)"
    code, banner, _err = cli("serve")
    assert code == 0 and f"  Crawler         Phiuto/{__version__} (+https://phiuto.example/bot; respects robots.txt)" \
        in banner.splitlines() and "Acme" not in banner
    monkeypatch.setattr(hosting_module, "metadata_reachable", lambda: True)
    code, _out, err = cli("admin", "status")
    assert code == 2 and "169.254.169.254" in err


@pytest.mark.parametrize("contact, named", [("https://phiuto.example/bot", "https://phiuto.example/bot"),
                                            ("mailto:bot@phiuto.example", "mailto:bot@phiuto.example"),
                                            ("http://phiuto.example/bot", "no contact configured"),
                                            ("https://phiuto.example/bot; evil", "no contact configured"),
                                            ("https://phiuto.exämple/bot", "no contact configured"),
                                            ("", "no contact configured")])
def test_the_register_sync_sidecar_of_a_public_deployment_sends_only_a_checked_contact(env, contact, named):
    """B1d review I-1: the compose sidecar shares the app's settings FILE, not the keys the compose file sets for the
    app alone — PHIUTO_PUBLIC_URL, FORWARDED_ALLOW_IPS — so ``load_hosting`` refuses there, and the sync fell back to
    the operator's unchecked PHIUTO_USER_AGENT and PHIUTO_CONTACT. It still names itself as the product, with a
    contact only when the public boot gate would accept it."""
    from phiuto import __version__
    from phiuto.registers_se import sync_user_agent

    env.update(PUBLIC)
    for app_only in ("PHIUTO_PUBLIC_URL", "FORWARDED_ALLOW_IPS", "PHIUTO_OFFLINE"):
        env.pop(app_only)
    env.update({"PHIUTO_EGRESS_FIREWALL": "attested", "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy",
                "PHIUTO_CONTACT_URL": contact, "PHIUTO_CONTACT": "https://acme.example/unchecked",
                "PHIUTO_USER_AGENT": "Acme/2.0 (+https://acme.example; respects robots.txt)"})
    with pytest.raises(HostingConfigError):
        load_hosting()                        # the branch the sidecar really takes
    assert sync_user_agent() == f"Phiuto/{__version__} (open-data client; {named})"


def _backdated_scouts(data_dir: Path, env: dict, days_ago: float, count: int = 1) -> list[tuple[str, str, str]]:
    """Scouts as a server left them ``days_ago`` days ago (the control plane's clock set back)."""
    from datetime import datetime, timedelta, timezone

    then = datetime.now(timezone.utc) - timedelta(days=days_ago)
    control, workspaces = open_tenancy(Settings(offline=True, data_dir=data_dir), load_hosting(env), clock=lambda: then)
    made = []
    for _ in range(count):
        ws_id, run_id = workspaces.unused_id(), uuid.uuid4().hex[:12]
        store = workspaces.store_for(ws_id)
        store.create_run(run_id, "https://nordlys.example/", {})
        store.update_run(run_id, status="done")
        token, _delete = control.add_public_run(run_id, ws_id)
        made.append((token, run_id, ws_id))
    workspaces.close_all()
    control.close()
    return made


def test_admin_sweep_in_public_mode_deletes_the_scouts_past_their_retention(cli, public_env, tmp_path):
    """B1d (audit R6): it printed a success summary and never removed an expired scout — the anonymous half of the
    sweep lived only in the server. It is ``Runs.sweep_public`` now, with honest counts."""
    ((old_token, old_run, old_ws),) = _backdated_scouts(tmp_path, public_env, 40)
    ((young_token, young_run, young_ws),) = _backdated_scouts(tmp_path, public_env, 1)
    code, out, err = cli("admin", "sweep")
    assert code == 0 and "1 anonymous scout(s) older than 30 days deleted" in out, (out, err)
    control = control_plane(tmp_path)
    assert control.public_run(old_token) is None and not (tmp_path / "ws" / old_ws).exists()
    assert control.public_run(young_token) == (young_run, young_ws) and (tmp_path / "ws" / young_ws).is_dir()
    control.close()
    assert _deletion_rows(tmp_path, old_ws) == [("retention", "public_run.deleted",
                                                 {"run_id": old_run, "reason": "retention"})]
    assert "0 anonymous scout(s)" in cli("admin", "sweep")[1], "the second sweep finds nothing to do"


def test_reapply_goes_on_past_a_scout_it_cannot_remove_and_exits_1_naming_it(cli, public_env, tmp_path, monkeypatch):
    """B1d (audit R3): it stopped at the first scout it could not remove — every later restored scout stayed live,
    "Nothing further was changed" was false, and a retry stopped at the same one."""
    data = tmp_path / "data"
    public_env["PHIUTO_DATA_DIR"] = str(data)
    (ta, ra, wa), (tb, rb, wb), (tc, rc, wc) = _scouts(data, public_env, 3)
    assert cli("admin", "backup", str(tmp_path / "nightly"))[0] == 0
    for run_id in (ra, rb, rc):
        assert cli("admin", "delete-scout", run_id)[0] == 0
    assert cli("admin", "backup", str(tmp_path / "pre-restore"))[0] == 0
    _restore(tmp_path / "nightly", data)
    pre = str(tmp_path / "pre-restore" / "control.sqlite3")
    real = shutil.rmtree

    def poisoned(path, *args, **kwargs):
        if Path(path).name == wb:
            raise PermissionError(13, "Permission denied")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(tenancy.shutil, "rmtree", poisoned)
    code, out, err = cli("admin", "reapply-deletions", "--since", "2000-01-01", "--from", pre)
    assert code == 1 and "2 deleted again" in out and "1 could not be" in out, (out, err)
    assert rb in err and "PermissionError" in err and ra not in err and rc not in err
    control = control_plane(data)
    assert control.public_run(ta) is None and control.public_run(tc) is None, "the scout after it was still done"
    assert control.public_run(tb) == (rb, wb) and (data / "ws" / wb).is_dir(), "its row kept: a retry finds it"
    control.close()
    monkeypatch.setattr(tenancy.shutil, "rmtree", real)                  # fixed: the retry finishes the job
    code, out, _err = cli("admin", "reapply-deletions", "--since", "2000-01-01", "--from", pre)
    assert code == 0 and "1 deleted again" in out and "2 already gone" in out


def test_a_takedown_after_a_restore_brought_back_only_the_directory_takes_the_directory(cli, public_env, tmp_path):
    """T-02: the recovery branches of deleted-stays-deleted, each on its own (seven mutations stayed green before).
    A restore of the workspace files only: no row opens the scout, but its directory — pages and all — is back."""
    ((token, run_id, ws_id),) = _scouts(tmp_path, public_env)
    shutil.copytree(tmp_path / "ws" / ws_id, tmp_path / "saved")
    assert cli("admin", "delete-scout", run_id)[0] == 0
    shutil.copytree(tmp_path / "saved", tmp_path / "ws" / ws_id)
    code, out, _err = cli("admin", "delete-scout", run_id)
    assert code == 0 and f"Scout {run_id} is taken down" in out and not (tmp_path / "ws" / ws_id).exists()
    assert [row[2]["reason"] for row in _deletion_rows(tmp_path, ws_id)] == ["takedown", "takedown"]
    # gone for good: said so, and nothing more is written
    code, out, _err = cli("admin", "delete-scout", run_id)
    assert code == 0 and "was already deleted" in out and len(_deletion_rows(tmp_path, ws_id)) == 2
    # a run id nobody issued a link for is not one of these
    code, _out, err = cli("admin", "delete-scout", uuid.uuid4().hex[:12])
    assert code == 1 and "no link was issued" in err


def test_reapply_takes_down_whatever_part_of_a_scout_a_restore_brought_back(cli, public_env, tmp_path):
    """T-02: the row alone (the control database restored, the volume not), the directory alone (the reverse), and
    a scout deleted twice — its takedown, then an earlier reapplication — counted once."""
    data = tmp_path / "data"
    public_env["PHIUTO_DATA_DIR"] = str(data)
    (ta, ra, wa), (tb, rb, wb), (tc, rc, wc) = _scouts(data, public_env, 3)
    assert cli("admin", "backup", str(tmp_path / "nightly"))[0] == 0
    shutil.copytree(data / "ws" / wb, tmp_path / "saved-b")
    for run_id in (ra, rb, rc):
        assert cli("admin", "delete-scout", run_id)[0] == 0
    assert cli("admin", "backup", str(tmp_path / "pre-restore"))[0] == 0
    # a: only its row came back; b: only its directory; c: nothing
    for suffix in ("", "-wal", "-shm"):
        (data / f"control.sqlite3{suffix}").unlink(missing_ok=True)
    shutil.copy2(tmp_path / "nightly" / "control.sqlite3", data / "control.sqlite3")
    control = control_plane(data)
    control._run("DELETE FROM public_runs WHERE run_id IN (?,?)", (rb, rc))       # noqa: SLF001 — shaping the restore
    control.close()
    shutil.copytree(tmp_path / "saved-b", data / "ws" / wb)
    assert not (data / "ws" / wa).exists()
    pre = str(tmp_path / "pre-restore" / "control.sqlite3")
    code, out, err = cli("admin", "reapply-deletions", "--since", "2000-01-01", "--from", pre)
    assert code == 0 and "Checked 3 deleted scout(s)" in out and "2 deleted again" in out and "1 already gone" in out
    control = control_plane(data)
    assert control.public_run(ta) is None, "the row that came back alone opens nothing again"
    control.close()
    assert not (data / "ws" / wb).exists(), "the directory that came back alone is gone again"
    assert [row[2]["reason"] for row in _deletion_rows(data, wa)] == ["reapplied"]
    assert [row[2]["reason"] for row in _deletion_rows(data, wb)] == ["reapplied"]
    # the pre-restore file now holds a takedown AND the live table a reapplication of the same scouts: one each
    code, out, _err = cli("admin", "reapply-deletions", "--since", "2000-01-01", "--from", pre)
    assert code == 0 and "Checked 3 deleted scout(s)" in out and "0 deleted again" in out and "3 already gone" in out


def test_status_of_a_hosted_service_counts_workspaces(cli, env, tmp_path):
    control = control_plane(tmp_path)
    control.create_workspace("Nordlys AB")
    control.close()
    code, out, _err = cli("admin", "status")
    assert code == 0 and "hosted" in out and "Workspaces      1" in out and "0 runs marked in progress" in out
    assert "results 180 days" in out and "ceiling" not in out


# ── the release check (spec §5.2) ────────────────────────────────────────────


def test_the_terms_version_in_the_code_is_the_one_the_legal_drafts_name():
    legal = REPO_ROOT / "docs" / "legal"
    version = r"`(\d{4}-\d{2}-\d{2}[A-Za-z0-9.\-]*)`"
    terms = (legal / "processor-terms.DRAFT.md").read_text(encoding="utf-8")
    row = next(line for line in terms.splitlines() if line.startswith("| **Terms version**"))
    assert re.search(version, row).group(1) == TERMS_VERSION
    disclosure = (legal / "byok-disclosure.md").read_text(encoding="utf-8")
    after = disclosure[disclosure.index("**Versioned by**"):]
    assert re.search(version, after).group(1) == TERMS_VERSION
