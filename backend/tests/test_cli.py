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
    code, out, err = cli("admin", "backup", str(tmp_path.parent / (tmp_path.name + "-bk")))
    assert code == 1 and broken_id in err and (tmp_path.parent / (tmp_path.name + "-bk") / "ws" / healthy_id / "phiuto.sqlite3").is_file()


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
    assert cli("admin", "sweep")[0] == 0 and cli("admin", "backup", str(tmp_path.parent / (tmp_path.name + "-bk")))[0] == 0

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
    # beside the data dir, not in it: no mode backs up into the directory it protects (review 2026-10-06)
    code, out, _err = cli("admin", "backup", env["PHIUTO_DATA_DIR"] + "-bk")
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
    # `admin backup` leaves anonymous scouts' workspaces out (decision 2026-10-07), so what brings them back after a restore
    # is a volume snapshot or an older backup: the scouts' directories as they were are kept here and put back after it
    snapshot = tmp_path / "volume-snapshot"
    shutil.copytree(data / "ws", snapshot)
    for run_id in (ra, rb, rc):
        assert cli("admin", "delete-scout", run_id)[0] == 0
    assert cli("admin", "backup", str(tmp_path / "pre-restore"))[0] == 0
    _restore(tmp_path / "nightly", data)
    shutil.copytree(snapshot, data / "ws", dirs_exist_ok=True)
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


def test_an_internet_facing_server_refuses_a_backup_inside_the_volume_it_protects(cli, env, tmp_path):
    """data-05: a copy in the data directory is lost with the volume and keeps erased scouts past their retention."""
    data = tmp_path / "data"
    env["PHIUTO_DATA_DIR"] = str(data)
    for inside in (data, data / "backups", data / "a" / "b"):
        code, _out, err = cli("admin", "backup", str(inside))
        assert code == 1 and "inside the data directory" in err, (inside, err)
    assert not (data / "backups").exists()


def test_backup_keep_days_writes_a_dated_copy_and_removes_older_dated_ones_only(cli, env, tmp_path):
    from datetime import datetime, timedelta, timezone
    data = tmp_path / "data"
    env["PHIUTO_DATA_DIR"] = str(data)
    root = tmp_path / "offhost"
    old_name = (datetime.now(timezone.utc) - timedelta(days=40)).strftime("%Y%m%dT%H%M%SZ")
    recent_name = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y%m%dT%H%M%SZ")
    for name in (old_name, recent_name, "keep-me-not-a-stamp"):
        (root / name).mkdir(parents=True)
    code, out, _err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 0, _err
    names = sorted(p.name for p in root.iterdir() if p.name != ".phiuto-backup.lock")   # the prune's lock file stays
    assert old_name not in names and recent_name in names and "keep-me-not-a-stamp" in names
    assert len(names) == 3                      # the recent one, the foreign one, and today's new dated directory
    fresh = next(n for n in names if n not in (recent_name, "keep-me-not-a-stamp"))
    assert (root / fresh / "control.sqlite3").is_file()
    assert "Removed 1 dated backup(s) older than 14 days" in out


def test_backup_keep_days_survives_a_stamp_that_is_not_a_date_and_a_symlink_named_like_one(cli, env, tmp_path):
    data = tmp_path / "data"
    env["PHIUTO_DATA_DIR"] = str(data)
    root = tmp_path / "offhost"
    (root / "20261399T000000Z").mkdir(parents=True)                 # shaped like a stamp, month 13: not a date
    target = tmp_path / "elsewhere"
    target.mkdir()
    (root / "20200101T000000Z").symlink_to(target, target_is_directory=True)
    code, _out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 0, err
    assert (root / "20261399T000000Z").is_dir() and target.is_dir() and (root / "20200101T000000Z").is_symlink()


@pytest.mark.parametrize("days", ["0", "-3", "x"])
def test_backup_keep_days_must_be_a_whole_number_of_at_least_one(cli, env, tmp_path, days):
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    with pytest.raises(SystemExit):                                  # argparse refuses it before anything runs
        cli("admin", "backup", str(tmp_path / "offhost"), "--keep-days", days)
    assert not (tmp_path / "offhost").exists()


def test_a_backup_that_fails_does_not_prune_the_older_ones(cli, env, tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from phiuto import __main__ as main
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    root = tmp_path / "offhost"
    old_name = (datetime.now(timezone.utc) - timedelta(days=40)).strftime("%Y%m%dT%H%M%SZ")
    (root / old_name).mkdir(parents=True)
    calls: list[int] = []
    monkeypatch.setattr(main, "_prune_backups", lambda r, d: calls.append(d) or 0)
    real_mkdir = main.Path.mkdir

    def mkdir(self, *a, **k):
        if self.parent == root and self.name != old_name:            # the new dated directory
            raise OSError("disk full")
        return real_mkdir(self, *a, **k)

    monkeypatch.setattr(main.Path, "mkdir", mkdir)
    code, _out, _err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code != 0 and calls == [] and (root / old_name).is_dir()


# ── backups that fail half-way, overlap, or aim at the data directory (review 2026-10-06) ─────────────────────────────

def _stamp(days_ago: float) -> str:
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y%m%dT%H%M%SZ")


def _seed(env: dict, data: Path, mode: str) -> None:
    """A data dir with a run in it, in the local layout (one phiuto.sqlite3) or the hosted one (control + a workspace)."""
    env["PHIUTO_DATA_DIR"] = str(data)
    if mode == "local":
        env["PHIUTO_MODE"] = "local"
        store = Store(data / "phiuto.sqlite3")
        store.create_run("a" * 12, "https://nordlys.example/", {})
        store.close()
        return
    control, workspaces = open_tenancy(Settings(offline=True, data_dir=data), load_hosting(env))
    workspaces.store_for(control.create_workspace("Nordlys AB").id).create_run("a" * 12, "https://nordlys.example/", {})
    workspaces.close_all()
    control.close()


def _files(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


@pytest.mark.parametrize("mode", ["local", "hosted"])
@pytest.mark.parametrize("dated", [True, False], ids=["keep-days", "same-directory"])
def test_a_backup_that_fails_half_way_leaves_nothing_and_the_previous_backup_whole(cli, env, tmp_path, monkeypatch,
                                                                                  mode, dated):
    """A copy that failed half-way (a full disk) left an empty database at the name a restore reads, and an empty database
    passes PRAGMA integrity_check: with --keep-days its dated directory became the newest "backup", and the hosted run
    said "Nothing further was changed". Every copy now goes through a .partial name inside the run's own .partial
    directory, renamed into place only once checked."""
    _seed(env, tmp_path / "data", mode)
    dest = tmp_path / "offhost"
    days = ["--keep-days", "14"] if dated else []
    code, _out, err = cli("admin", "backup", str(dest), *days)
    assert code == 0, err
    previous, paths = _files(dest), sorted(dest.rglob("*"))
    assert any(path.name.endswith(".sqlite3") for path in previous)

    def full_disk(self, path: Path) -> Path:            # what SQLite leaves when no page can be written: an empty file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Store, "backup", full_disk)
    monkeypatch.setattr(ControlPlane, "backup", full_disk)
    code, out, err = cli("admin", "backup", str(dest), *days)
    assert code == 1 and "Backed up" not in out and "Nothing further was changed" not in err, (out, err)
    assert _files(dest) == previous                                     # the previous backup, byte for byte
    assert sorted(dest.rglob("*")) == paths                              # and no new dated directory, no .partial
    assert ("left no half-written copy" in err) if mode == "hosted" else ("local (OperationalError)" in err)


@pytest.mark.parametrize("days", ["36501", "9" * 310])
def test_backup_keep_days_past_a_century_is_refused_before_anything_is_written(cli, env, tmp_path, days):
    """A 310-digit --keep-days was taken: the copy was written, then the prune died on an OverflowError."""
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    with pytest.raises(SystemExit):
        cli("admin", "backup", str(tmp_path / "offhost"), "--keep-days", days)
    assert not (tmp_path / "offhost").exists()
    assert cli("admin", "backup", str(tmp_path / "offhost"), "--keep-days", "36500")[0] == 0


@pytest.mark.skipif(tenancy.fcntl is None, reason="no flock on this platform: the prune runs unlocked there")
def test_a_prune_another_backup_run_holds_is_left_to_it_and_this_backup_still_succeeds(cli, env, tmp_path):
    """Two runs pruning one directory removed each other's entries from under them: two of three overlapping --keep-days
    runs exited 1 ("FileNotFoundError. Nothing further was changed") after their backups were written."""
    import fcntl
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    root = tmp_path / "offhost"
    old = root / _stamp(40)
    old.mkdir(parents=True)
    with open(root / ".phiuto-backup.lock", "a+") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)                 # another run is pruning now
        code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 0, err
    assert "were left to the other backup run that is pruning" in out and "Backed up 1 database(s)" in out and old.is_dir()
    code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")    # it has let go
    assert code == 0 and "Removed 1 dated backup(s) older than 14 days" in out and not old.exists(), err
    assert len([p for p in root.iterdir() if p.is_dir()]) == 2                  # the two new ones, never one over the other


def test_an_old_backup_already_gone_when_the_prune_reaches_it_is_not_an_error(cli, env, tmp_path, monkeypatch):
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    root = tmp_path / "offhost"
    raced, other = root / _stamp(41), root / _stamp(40)
    raced.mkdir(parents=True)
    other.mkdir()
    real_rmtree = shutil.rmtree

    def rmtree(path, *args, **kwargs):
        if Path(path) == raced:                                       # another remover got there first
            real_rmtree(path)
            raise FileNotFoundError(2, "No such file or directory", str(path))
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(shutil, "rmtree", rmtree)
    code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 0, err
    assert "Removed 1 dated backup(s)" in out and not raced.exists() and not other.exists()


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root removes a read-only directory anyway")
def test_a_prune_that_fails_after_a_good_backup_says_the_backup_succeeded(cli, env, tmp_path):
    """An old backup the prune could not remove ended the command on "The command failed: PermissionError. Nothing further
    was changed." — after the new backup was written and another old one deleted. The backup is said first, then what
    the prune removed, then — exit 1 — that only the pruning failed, naming what is left."""
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    root = tmp_path / "offhost"
    stuck, removable = root / _stamp(41), root / _stamp(40)
    for old in (stuck, removable):
        (old / "ws").mkdir(parents=True)
        (old / "ws" / "phiuto.sqlite3").write_text("an old copy", encoding="utf-8")
    os.chmod(stuck / "ws", 0o500)
    try:
        code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    finally:
        os.chmod(stuck / "ws", 0o700)
    assert code == 1 and "Nothing further was changed" not in err
    assert "Backed up 1 database(s)" in out and "Removed 1 dated backup(s) older than 14 days" in out
    assert "The backup above succeeded; only the pruning failed" in err and f"{stuck.name} (PermissionError)" in err
    fresh = [p for p in root.iterdir() if p.is_dir() and p not in (stuck, removable)]
    assert len(fresh) == 1 and (fresh[0] / "control.sqlite3").is_file() and stuck.is_dir() and not removable.exists()


def test_a_local_backup_into_the_data_directory_is_refused_and_the_live_database_left_alone(cli, env, tmp_path):
    """Only an internet-facing server refused it: in local mode `admin backup <data dir>` copied the live database onto
    itself and said "Backed up 1 database(s)". A symlink to the data dir, and on a case-insensitive disk another
    spelling of it, is the data dir too."""
    data = tmp_path / "data"
    _seed(env, data, "local")
    live = data / "phiuto.sqlite3"
    before = live.read_bytes()
    link = tmp_path / "to-data"
    link.symlink_to(data, target_is_directory=True)
    inside = [data, data / "backups", link, link / "nightly"]
    upper = data.with_name(data.name.upper())
    if upper.exists() and os.path.samefile(upper, data):                 # a case-insensitive disk (macOS's default)
        inside.append(upper)
    for path in inside:
        for days in ([], ["--keep-days", "7"]):
            code, out, err = cli("admin", "backup", str(path), *days)
            assert code == 1 and "inside the data directory" in err and "Nothing was written" in err, (path, err)
            assert "Backed up" not in out
    assert live.read_bytes() == before and not (data / "backups").exists() and not list(data.rglob("*.partial"))


# ── what a backup run killed mid-way leaves, and which later run removes it (review 2026-10-07) ───────────────────────

# `admin backup` in a process SIGKILLed right before the rename of its Nth checked copy — as kill -9, the OOM killer, or a
# timeout's SIGTERM (Python has no handler for it) end one: no `finally` runs, and the copy stays under its .partial name.
_KILLED_MID_COPY = """
import os, pathlib, signal, sys
import phiuto.config as config
config.REPO_ROOT = config.BACKEND_DIR = pathlib.Path(sys.argv[1])          # no developer's .env
from phiuto import __main__ as cli
real, renamed = os.replace, []
def replace(source, target, *args, **kwargs):
    if str(source).endswith(".partial"):
        renamed.append(source)
        if len(renamed) == int(sys.argv[2]):
            os.kill(os.getpid(), signal.SIGKILL)
    return real(source, target, *args, **kwargs)
os.replace = replace
sys.exit(cli.main(sys.argv[3:]))
"""


def _killed_backup(env: dict, tmp_path: Path, nth: int, *argv: str, sig: str = "SIGKILL") -> "subprocess.CompletedProcess[str]":
    import signal
    import subprocess
    import sys
    nowhere = tmp_path / "no-dotenv"
    nowhere.mkdir(exist_ok=True)
    script = _KILLED_MID_COPY.replace("signal.SIGKILL", f"signal.{sig}")
    run = subprocess.run([sys.executable, "-c", script, str(nowhere), str(nth), "admin", "backup", *argv],
                         env={"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), **env},
                         cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, timeout=120)
    if sig == "SIGKILL":
        assert run.returncode == -signal.SIGKILL, run.stdout + run.stderr
    return run


@pytest.mark.skipif(not hasattr(os, "kill") or os.name != "posix", reason="signals a process")
@pytest.mark.parametrize("argv", [(), ("--keep-days", "14")])
def test_a_backup_asked_to_stop_by_sigterm_cleans_up_after_itself(cli, env, tmp_path, argv):
    """A `timeout`, systemd or an orchestrator's stop sends SIGTERM, and Python has no handler of its own: the process died
    where it stood with a complete copy under a .partial name. The command now turns it into an exit, so the cleanup runs."""
    import signal
    _seed(env, tmp_path / "data", "hosted")
    root = tmp_path / "offhost"
    run = _killed_backup(env, tmp_path, 1, str(root), *argv, sig="SIGTERM")
    assert run.returncode == 128 + signal.SIGTERM, run.stdout + run.stderr
    assert not list(root.rglob("*.partial")), "nothing unfinished is left behind"


def _days_ago(path: Path, days: float) -> None:
    """Last written ``days`` ago — ``path`` itself, never what a symlink points at."""
    import time
    then = time.time() - days * 86400
    os.utime(path, (then, then), follow_symlinks=False)


@pytest.mark.skipif(not hasattr(os, "kill") or os.name != "posix", reason="kills a process with SIGKILL")
def test_a_dated_backup_killed_mid_way_is_removed_by_a_later_run_once_it_is_a_day_old(cli, env, tmp_path):
    """Its work directory, <stamp>.<8 hex>.partial, held a whole owner-only copy that no later run removed: the prune reads
    only names that are a stamp and nothing else. A later run removes it under the prune lock once its stamp is a day
    old; a younger one may be a run copying now, and nothing named otherwise — or a symlink — is touched."""
    _seed(env, tmp_path / "data", "hosted")
    root = tmp_path / "offhost"
    _killed_backup(env, tmp_path, 1, str(root), "--keep-days", "14")
    (leftover,) = [path for path in root.iterdir() if path.name.endswith(".partial")]
    assert list(leftover.glob("control.sqlite3.*.partial")), "the control plane's copy, written and left under no date"
    code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")       # at once: a run may be copying now
    assert code == 0 and leftover.is_dir() and "unfinished" not in out, (out, err)

    old = leftover.rename(root / (_stamp(2) + leftover.name[16:]))               # its run started two days ago
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "keep.txt").write_text("not a backup", encoding="utf-8")
    untouched = [root / f"{_stamp(2)}.partial", root / f"{_stamp(2)}.ABCDEF12.partial",
                 root / f"{_stamp(2)}.abcdef12.partial.keep", root / f"{_stamp(2)[:9]}999999Z.abcdef12.partial"]
    for path in untouched:
        path.mkdir()
    link = root / f"{_stamp(3)}.0123abcd.partial"
    link.symlink_to(target, target_is_directory=True)
    a_file = root / f"{_stamp(3)}.0123abce.partial"
    a_file.write_text("not a directory", encoding="utf-8")
    code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 0, err
    assert not old.exists() and "Removed 1 unfinished backup director(ies)" in out, out
    assert all(path.is_dir() for path in untouched) and a_file.is_file()
    assert link.is_symlink() and (target / "keep.txt").read_text(encoding="utf-8") == "not a backup"
    assert len([path for path in root.iterdir() if re.fullmatch(r"\d{8}T\d{6}Z", path.name)]) == 2   # the two good runs'


@pytest.mark.skipif(not hasattr(os, "kill") or os.name != "posix", reason="kills a process with SIGKILL")
def test_a_copy_killed_before_its_rename_is_removed_by_a_later_run_once_it_is_a_day_old(cli, env, tmp_path):
    """<name>.<8 hex>.partial beside a target held a COMPLETE copy, and no run removed it. Every run now sweeps the ones
    last written more than a day ago, before it copies; a younger one, a symlink and any other name stay."""
    _seed(env, tmp_path / "data", "hosted")
    dest = tmp_path / "offhost"
    _killed_backup(env, tmp_path, 1, str(dest))                     # killed at the control plane's copy
    _killed_backup(env, tmp_path, 2, str(dest))                     # and, another time, at a workspace's
    left = sorted(dest.rglob("*.partial"))
    assert sorted(path.name.split(".")[0] for path in left) == ["control", "phiuto"], left
    code, out, err = cli("admin", "backup", str(dest))              # at once: kept, they may be a run copying now
    assert code == 0 and all(path.is_file() for path in left) and "unfinished" not in out, (out, err)

    for path in left:
        _days_ago(path, 2)
    fresh = dest / "phiuto.sqlite3.0123abcd.partial"
    fresh.write_bytes(b"a run copying now")
    outside = tmp_path / "elsewhere.sqlite3"
    outside.write_bytes(b"not a backup")
    link = dest / "control.sqlite3.0badc0de.partial"
    link.symlink_to(outside)
    others = [dest / "notes.sqlite3.abcdef12.partial", dest / "control.sqlite3.abcdef12.partial.keep",
              dest / "control.sqlite3.ABCDEF12.partial"]
    for path in others:
        path.write_bytes(b"not ours")
    a_dir = dest / "control.sqlite3.abcdef13.partial"
    a_dir.mkdir()
    for path in (link, *others, a_dir):
        _days_ago(path, 2)
    code, out, err = cli("admin", "backup", str(dest))
    assert code == 0, err
    assert not any(path.exists() for path in left) and "Removed 2 unfinished copy(ies)" in out, out
    assert fresh.is_file() and link.is_symlink() and outside.read_bytes() == b"not a backup"
    assert all(path.is_file() for path in others) and a_dir.is_dir()


def test_a_dated_backup_that_misses_a_workspace_keeps_the_old_ones_and_leaves_nothing_partial(cli, env, tmp_path,
                                                                                            monkeypatch):
    """One unreadable workspace and --keep-days: exit 1 naming it, every dated backup kept (a run that failed must not
    eat the old ones), no .partial left — and the prune runs only after what failed was reported, never in its place."""
    from phiuto import __main__ as cli_module
    settings = Settings(offline=True, data_dir=tmp_path / "data")
    env["PHIUTO_DATA_DIR"] = str(settings.data_dir)
    control, workspaces = open_tenancy(settings, load_hosting(env))
    broken_id, healthy_id = sorted(control.create_workspace(name).id for name in ("Nordlys AB", "Dalarna Mekan AB"))
    workspaces.store_for(healthy_id).create_run("a" * 12, "https://nordlys.example/", {})
    workspaces.close_all()
    control.close()
    broken = settings.data_dir / "ws" / broken_id / "phiuto.sqlite3"
    broken.parent.mkdir(parents=True, exist_ok=True)
    broken.write_bytes(b"this is not a database " * 200)
    root = tmp_path / "offhost"
    old = root / _stamp(40)
    old.mkdir(parents=True)
    (old / "control.sqlite3").write_text("an old copy", encoding="utf-8")
    said: list = []
    real_report, real_prune = cli_module._left_out, cli_module._prune_after_backup
    monkeypatch.setattr(cli_module, "_left_out", lambda failures, what: said.append(
        ("reported", [ws_id for ws_id, _error in failures])) or real_report(failures, what))
    monkeypatch.setattr(cli_module, "_prune_after_backup", lambda r, d: said.append("pruned") or real_prune(r, d))

    code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 1 and f"{broken_id} (DatabaseError)" in err and "could not be backed up" in err, err
    assert said == [("reported", [broken_id])]
    assert (old / "control.sqlite3").read_text(encoding="utf-8") == "an old copy"
    assert not list(root.rglob("*.partial"))
    made = [path for path in root.iterdir() if path.is_dir() and path != old]
    assert len(made) == 1 and (made[0] / "ws" / healthy_id / "phiuto.sqlite3").is_file()

    broken.unlink()                                                    # repaired: the next run is whole, and prunes
    said.clear()
    code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 0 and said == [("reported", []), "pruned"] and not old.exists(), (out, err)


@pytest.mark.skipif(tenancy.fcntl is None, reason="no flock on this platform: the prune runs unlocked there")
def test_a_backup_root_with_no_lock_daemon_is_pruned_without_the_lock_and_says_so(cli, env, tmp_path, monkeypatch, caplog):
    """A share with no lock daemon answers flock with ENOLCK (or EOPNOTSUPP), not BlockingIOError: that is no other run
    pruning, so the prune goes ahead unlocked, as off POSIX, with a warning — not a failed command."""
    import errno

    from phiuto import __main__ as cli_module
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    root = tmp_path / "offhost"
    old = root / _stamp(40)
    old.mkdir(parents=True)

    def no_lock_daemon(fd, operation):
        raise OSError(errno.ENOLCK, "No locks available")

    monkeypatch.setattr(cli_module.fcntl, "flock", no_lock_daemon)
    with caplog.at_level(logging.WARNING, logger="phiuto.__main__"):
        code, out, err = cli("admin", "backup", str(root), "--keep-days", "14")
    assert code == 0, err
    assert "Backed up 1 database(s)" in out and "Removed 1 dated backup(s) older than 14 days" in out and not old.exists()
    assert "does not support locks: pruning without one" in caplog.text


NO_SUCH_USER = "~phiuto-no-such-user-9"


def test_a_tilde_user_this_machine_does_not_have_is_a_sentence_not_a_traceback(cli, env, tmp_path, monkeypatch):
    """``Path.expanduser`` raises RuntimeError for ``~name/`` when no user ``name`` exists: as a backup's destination it
    was "The command failed: RuntimeError", and as PHIUTO_DATA_DIR every command but the doctor raised a traceback."""
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: pytest.fail("serve must not start without its data directory"))
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    code, out, err = cli("admin", "backup", f"{NO_SUCH_USER}/backups")
    assert code == 1 and "starts with ~ and a user name this machine does not have" in err, err
    assert "Nothing was written" in err and "RuntimeError" not in err and not list(tmp_path.rglob("backups"))
    env["PHIUTO_DATA_DIR"] = f"{NO_SUCH_USER}/data"
    for argv in (["admin", "backup", str(tmp_path / "bk")], ["admin", "workspaces"], ["serve"], ["test-jev"]):
        code, out, err = cli(*argv)
        assert code == 2 and f"The data directory {NO_SUCH_USER}/data cannot be used (RuntimeError)" in err, (argv, err)
        assert "Traceback" not in err and "~name/" in err
    assert not (tmp_path / "bk").exists()


def test_a_restore_file_under_a_user_this_machine_does_not_have_is_a_sentence(cli, env, tmp_path):
    env.update({"PHIUTO_MODE": "public", "PHIUTO_CLIENT_ORIGIN": "https://phiuto.example",
                "PHIUTO_MAX_DAILY_SPEND_EUR": "40", "FORWARDED_ALLOW_IPS": "172.28.0.0/24"})
    code, _out, err = cli("admin", "reapply-deletions", "--since", "2026-01-01", "--from", f"{NO_SUCH_USER}/control.sqlite3")
    assert code == 1 and "starts with ~ and a user name this machine does not have" in err and "RuntimeError" not in err


def test_test_jev_posts_to_the_address_it_prints_with_a_key_from_the_environment_only(cli, env, monkeypatch, capsys):
    """review 2026-10-06: it printed TYPESAFE_BASE_URL as its target and posted to TypeSafe's own address whatever that
    said — an OpenRouter key, which its help invited, went to TypeSafe — and --key put the key in every process list for
    as long as the run lasted. Every HTTP client the command builds answers here: nothing leaves this machine."""
    import httpx

    from phiuto.jev import TYPESAFE_API_URL
    seen: list[str] = []
    real_init = httpx.AsyncClient.__init__

    def init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(lambda request: seen.append(str(request.url)) or httpx.Response(401, json={}))
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", init)
    jev_key = "ts-live-" + "K3y" * 12
    with pytest.raises(SystemExit):
        main(["test-jev", "--help"])
    usage = capsys.readouterr().out
    assert "--key" not in usage and "OpenRouter" not in usage and "TYPESAFE_API_KEY" in usage
    with pytest.raises(SystemExit):
        main(["test-jev", "--key", jev_key])                                  # the flag is gone
    capsys.readouterr()
    assert seen == []
    env["TYPESAFE_API_KEY"] = jev_key
    code, out, err = cli("test-jev", "--iterations", "1")
    assert code == 1 and seen and set(seen) == {TYPESAFE_API_URL}               # refused (401) at the address it printed
    assert f"Target URL:    {TYPESAFE_API_URL}" in out and jev_key not in out + err
    seen.clear()
    env["TYPESAFE_BASE_URL"] = "https://openrouter.ai/api/v1/systemone"          # a key meant for another address
    code, out, err = cli("test-jev", "--iterations", "1")
    assert code == 2 and seen == [] and "Nothing was sent" in err and "TYPESAFE_BASE_URL" in err
    assert jev_key not in out + err


@pytest.mark.parametrize("raw", ["10,5", "nan", "-1"])
def test_a_spend_ceiling_that_cannot_be_read_is_named_by_every_command(cli, env, raw):
    """Each said that the data directory could not be used."""
    env.update({"PHIUTO_MODE": "local", "PHIUTO_DAY_EUR": raw})
    for argv in (["serve"], ["run", "nordlys.example"], ["watch", "list"], ["doctor"]):
        code, out, err = cli(*argv)
        assert code != 0 and "PHIUTO_DAY_EUR must be a number of euros" in out + err, argv
        assert "data directory" not in (out + err).lower(), argv


def test_a_data_directory_that_can_only_be_read_is_refused_at_the_start_and_a_full_disk_is_not(cli, env, monkeypatch, tmp_path):
    """The server started, answered its health check and failed every request."""
    import errno
    import tempfile

    env["PHIUTO_MODE"] = "local"

    def refuse(code: int):
        def probe(*_args, **_kw):
            raise OSError(code, "no")
        monkeypatch.setattr(tempfile, "TemporaryFile", probe)
    refuse(errno.EROFS)
    code, _out, err = cli("watch", "list")
    assert code == 2 and f"The data directory {tmp_path} cannot be used (OSError)" in err and "write to" in err
    refuse(errno.ENOSPC)
    assert cli("watch", "list")[0] == 0


@pytest.mark.parametrize("port", ["70000", "-5"])
def test_a_number_that_is_no_port_is_a_sentence(cli, env, port):
    env.update({"PHIUTO_MODE": "local", "PHIUTO_PORT": port})
    code, _out, err = cli("serve")
    assert code == 2 and f"{port} is not a port" in err


def test_one_ctrl_c_at_the_question_before_the_search_is_a_no(monkeypatch):
    """Inside the event loop it only cancelled the task, and ``input`` went on waiting; a "y" then started the search."""
    import asyncio
    import signal

    from phiuto.__main__ import _yes

    def ctrl_c_then_yes(_prompt: str) -> str:
        signal.raise_signal(signal.SIGINT)
        return "y"
    monkeypatch.setattr("builtins.input", ctrl_c_then_yes)

    async def ask() -> tuple[bool, bool]:
        before = signal.getsignal(signal.SIGINT)
        return _yes("Search now?"), signal.getsignal(signal.SIGINT) is before
    assert asyncio.run(ask()) == (False, True)


@pytest.mark.parametrize("wrong", ["noul", "choice", "score"])
def test_test_jev_fails_when_an_answer_is_wrong(cli, env, monkeypatch, wrong):
    """It said "All Invariants Satisfied: True" and exited 0 whatever came back, as long as something did."""
    import httpx

    answers = {"noul": {"type": "noul", "noul": 0.94}, "choice": {"type": "choice", "choice": "operating_company", "confidence": 0.9},
               "score": {"type": "score", "score": 1.8, "confidence": 0.9}}
    bad = {"noul": {"type": "noul", "noul": 0.01}, "choice": {"type": "choice", "choice": "aggregator", "confidence": 0.9},
           "score": {"type": "score", "score": 0.1, "confidence": 0.9}}
    real_init = httpx.AsyncClient.__init__

    def answer(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)["questions"]
        return httpx.Response(200, json={"model": "jev-latest", "answers": {
            name: (bad if question["type"] == wrong else answers)[question["type"]] for name, question in asked.items()}})

    def init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(answer)
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", init)
    env["TYPESAFE_API_KEY"] = "ts-live-" + "K3y" * 12
    code, out, _err = cli("test-jev", "--iterations", "1")
    assert code == 1 and "All Invariants Satisfied: False" in out, out


def test_a_backup_leaves_anonymous_scouts_out_and_keeps_the_accounts_workspaces(cli, env, tmp_path):
    """FOUNDER-ACTIONS A7, decided 2026-10-07: anonymous scouts are disposable and kept 30 days, and a copy would hold what a
    visitor deleted (or retention removed) long after the promise ended. An account's workspace is backed up as before."""
    data = tmp_path / "data"
    _seed(env, data, "hosted")
    control, workspaces = open_tenancy(Settings(offline=True, data_dir=data), load_hosting(env))
    scout_ws = control.create_workspace("anonymous scout").id
    workspaces.store_for(scout_ws).create_run("b" * 12, "https://nordlys.example/", {})
    control.add_public_run("b" * 12, scout_ws)
    workspaces.close_all()
    control.close()
    dest = tmp_path / "offhost"
    code, out, err = cli("admin", "backup", str(dest))
    assert code == 0, err
    copied = sorted(path.relative_to(dest).parts[1] for path in dest.glob("ws/*/phiuto.sqlite3"))
    assert len(copied) == 1 and copied[0] != scout_ws, copied
    assert (dest / "control.sqlite3").is_file() and "1 anonymous scout(s)" in out


def test_a_backup_root_created_by_keep_days_is_owner_only_like_one_made_without_it(cli, env, tmp_path):
    """Only the dated directory was made 0700: `mkdir(mode, parents=True)` gives the directories above the leaf the default
    mode, so a root this command created was world-listable (0755) with --keep-days and 0700 without it."""
    env["PHIUTO_DATA_DIR"] = str(tmp_path / "data")
    for name, extra in (("dated", ("--keep-days", "14")), ("plain", ())):
        root = tmp_path / "fresh" / name
        code, _out, err = cli("admin", "backup", str(root), *extra)
        assert code == 0, err
        assert root.stat().st_mode & 0o077 == 0, (name, oct(root.stat().st_mode))


def test_erase_refuses_one_letter_names_what_never_finished_and_rewrites_saved_profiles(cli, env, tmp_path):
    code, _out, err = cli("admin", "erase", "--name", "A", "--domain", PERSON_DOMAIN)
    assert code == 1 and "at least two letters" in err

    control, workspaces = open_tenancy(Settings(offline=True, data_dir=tmp_path), load_hosting(env))
    ws, fresh = control.create_workspace("Nordlys AB"), control.create_workspace("Dalarna Mekan AB")
    workspaces.store_for(ws.id).write("INSERT INTO meta(key,value) VALUES('erasing:abc','gotland-glas.example')")
    control.update_workspace(fresh.id, profile={"brief": f"Never contact {PERSON}."})       # no database of its own yet
    workspaces.close_all()
    control.close()

    code, out, _err = cli("admin", "sweep")
    assert code == 0 and "gotland-glas.example" in out and "is not finished; file it again" in out
    code, out, _err = cli("admin", "erase", "--name", PERSON, "--domain", PERSON_DOMAIN)
    assert code == 0 and "1 saved profile(s) rewritten" in out and "gotland-glas.example" in out
    assert PERSON not in out
    control = control_plane(tmp_path)
    assert control.get_workspace(fresh.id).profile == {"brief": "Never contact [erased on request]."}
    control.close()
