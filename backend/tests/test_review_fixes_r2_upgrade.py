"""A workspace written before company memory existed is filled once from what it kept (docs/adr/0024), and the legal
drafts name every action the audit table records.

The old data here is shaped as that version wrote it: its own schema for the tables that matter, a lead as its ``Lead``
was dumped (a company's domain was the registrable one, so a hosting platform's customer carries the platform's), marks
in ``outcomes`` alone, and an erasure as one hash per person under the file's own pepper."""

from __future__ import annotations

import ast
import asyncio
import dataclasses
import hashlib
import json
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from phiuto import config, control, history, marks, memory
from phiuto import hosting as hosting_module
from phiuto.__main__ import main
from phiuto.config import REPO_ROOT, Settings
from phiuto.engine import Engine
from phiuto.evalkit.dbread import ReadOnlyStore
from phiuto.hosting import Hosting
from phiuto.models import RunOptions
from phiuto.store import Store
from phiuto.tenancy import Workspaces

_OLD_SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  status TEXT NOT NULL, stage TEXT NOT NULL DEFAULT '', website TEXT NOT NULL,
  options_json TEXT NOT NULL DEFAULT '{}', model_json TEXT, goal_json TEXT,
  plan_json TEXT, result_json TEXT, error TEXT, extras_json TEXT, strategy_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts TEXT NOT NULL, kind TEXT NOT NULL,
  message TEXT NOT NULL, data_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS outcomes (
  run_id TEXT NOT NULL, lead_id TEXT NOT NULL, mark TEXT NOT NULL, ts TEXT NOT NULL,
  PRIMARY KEY (run_id, lead_id)
);
CREATE TABLE IF NOT EXISTS erasure_index (hash TEXT PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
_PEPPER = "0123456789abcdef"


def ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


def lead(domain: str, name: str, *, website: str = "", person: str = "", colleague: str = "") -> dict[str, Any]:
    def someone(who: str) -> dict[str, Any]:
        return {"id": "p-" + who[:3], "name": who, "title": "Ägare", "function": "", "seniority": "", "relation": "owner",
                "profile_url": "", "evidence": [], "corroborated": False, "contact_route": None}

    return {"id": "lead-" + name, "rank": 1, "status": "qualifying" if person else "company_only",
            "company": {"id": "c-" + name, "name": name, "domain": domain, "website": website or f"https://{domain}/",
                        "orgnr": "", "country": "", "city": "Gävle", "sector": "Manufacturing", "employees": "40",
                        "description": "", "origin": "search", "origin_note": "", "found_via": "", "register_name": "",
                        "register_url": "", "register_country": "", "evidence": [], "profiles": []},
            "person": someone(person) if person else None,
            "buying_group": [someone(colleague)] if colleague else [],
            "criteria": [], "signals": [], "why": [], "why_not": [], "raise_confidence": [], "gaps": []}


def erasure_hash(name: str, domain: str, pepper: str = _PEPPER) -> str:
    return hashlib.sha256(f"{pepper}|{name.casefold()}|{domain}".encode()).hexdigest()


def add_run(con: sqlite3.Connection, run_id: str, leads: list[Any] | str | None, *, status: str = "done",
            days: int = 30) -> None:
    result = leads if leads is None or isinstance(leads, str) else json.dumps({"leads": leads, "rejected": []})
    con.execute("INSERT INTO runs(id,created_at,updated_at,status,website,result_json) VALUES(?,?,?,?,?,?)",
                (run_id, ago(days), ago(days), status, "https://nordlys.example", result))


def add_mark(con: sqlite3.Connection, run_id: str, name: str, mark: str, *, days: int = 5) -> None:
    con.execute("INSERT OR REPLACE INTO outcomes(run_id,lead_id,mark,ts) VALUES(?,?,?,?)",
                (run_id, "lead-" + name, mark, ago(days)))


def old_workspace(path: Path, fill) -> Path:
    """A file as the earlier version left it, with ``fill(connection)`` putting its rows in."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path))) as con:
        con.executescript(_OLD_SCHEMA)
        con.execute("INSERT INTO meta(key,value) VALUES('erasure_pepper',?)", (_PEPPER,))
        fill(con)
        con.commit()
    return path


def remembered(store: Store) -> dict[str, dict[str, Any]]:
    return {row["company_key"]: row for row in memory.companies(store)}


def keys_in(path: Path) -> set[str]:
    """The remembered companies as the file has them, read without opening it as a workspace."""
    with closing(sqlite3.connect(str(path))) as con:
        return {row[0] for row in con.execute("SELECT company_key FROM company_memory")}


def a_history(con: sqlite3.Connection) -> None:
    add_run(con, "r1", [lead("acme.example", "Acme AB", person="Anna Berg"), lead("bravo.example", "Bravo AB"),
                        lead("charlie.example", "Charlie AB"), lead("delta.example", "Delta AB"),
                        lead("wixsite.com", "Echo AB", website="https://echo.wixsite.com/start")], days=60)
    add_run(con, "r2", [lead("acme.example", "Acme Group AB"), lead("foxtrot.example", "Foxtrot AB")], days=10)
    add_run(con, "r3", [lead("golf.example", "Golf AB"), lead("hotel.example", "Hotel AB")], status="cancelled")
    add_run(con, "r4", None, days=400)                       # its result was swept: nothing says which company
    add_mark(con, "r1", "Bravo AB", "bad_fit")
    add_mark(con, "r1", "Charlie AB", "won")
    add_mark(con, "r1", "Delta AB", "meeting")
    add_mark(con, "r3", "Hotel AB", "skip")
    add_mark(con, "r4", "Gone AB", "bad_fit")


_STATES = {"acme.example": "delivered", "bravo.example": "dismissed", "charlie.example": "customer",
           "delta.example": "delivered", "echo.wixsite.com": "delivered", "foxtrot.example": "delivered",
           "hotel.example": "dismissed"}


# ── what is filled in ────────────────────────────────────────────────────────


def test_an_old_workspace_remembers_what_it_was_given_and_what_was_marked(settings):
    store = Store(old_workspace(settings.db_path, a_history))

    got = remembered(store)
    assert {key: row["state"] for key, row in got.items()} == _STATES
    assert (got["acme.example"]["name"], got["acme.example"]["first_run_id"], got["acme.example"]["last_run_id"]) == (
        "Acme Group AB", "r1", "r2")
    known = memory.known_companies(store, settings, RunOptions(), "nordlys.example")
    assert all(key in known for key in _STATES) and "golf.example" not in known
    assert {row["company_key"] for row in store.export_all()["company_memory"]} == set(_STATES)


def test_the_same_search_after_an_upgrade_does_not_deliver_the_old_leads_again(settings):
    given = ["hallsta-verkstad.example", "gotland-glas.example", "norrland-tra.example"]
    old_workspace(settings.db_path, lambda con: add_run(con, "old1", [lead(d, d.split(".")[0]) for d in given]))
    store = Store(settings.db_path)

    async def search() -> str:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions())
        await engine.handles[run_id].task
        return run_id

    result = store.get_run(asyncio.run(search()))["result"]
    assert result["leads"] and not {item["company"]["domain"] for item in result["leads"]} & set(given)
    skipped = {entry["domain"] for entry in result["rejected"] if entry["reason_code"] == "already_delivered"}
    assert skipped == set(given)


# ── the rules a normal write obeys ───────────────────────────────────────────


def with_erasures(con: sqlite3.Connection) -> None:
    """Two erasures filed before the upgrade. The runs after them still name the companies: the old version took the
    person record out of a later result, and left a company's own name and domain."""
    for name, domain in (("Karin Lindqvist", "karinlindqvist.example"), ("Olle Nyström", "nystrombygg.example")):
        con.execute("INSERT INTO erasure_index(hash,created_at) VALUES(?,?)", (erasure_hash(name, domain), ago(90)))
    add_run(con, "r1", [lead("karinlindqvist.example", "KL Redovisning"),          # the domain spells her
                        lead("nystrombygg.example", "Olle Nyström Bygg"),          # the company's name holds him
                        lead("gamma.example", "[erased on request] Konsult"),      # cut out of the name at the time
                        lead("delta.example", "Delta AB")])
    add_mark(con, "r1", "KL Redovisning", "bad_fit")


def test_nobody_erased_comes_back_with_the_old_runs(settings):
    store = Store(old_workspace(settings.db_path, with_erasures))
    assert list(remembered(store)) == ["delta.example"]


def test_an_erasure_another_workspace_filed_holds_too(tmp_path):
    path = old_workspace(tmp_path / "phiuto.sqlite3", lambda con: add_run(con, "r1", [
        lead("nystrombygg.example", "Olle Nyström Bygg"), lead("delta.example", "Delta AB")]))
    filed = {erasure_hash("Olle Nyström", "nystrombygg.example", "from-the-secret")}
    store = Store(path, pepper="from-the-secret", is_globally_erased=filed.__contains__)
    assert list(remembered(store)) == ["delta.example"]


def test_an_erasure_filed_while_it_is_being_filled_holds(settings, monkeypatch):
    path = old_workspace(settings.db_path, a_history)
    ask = memory._unerased

    def ask_then_erase(store, found):
        answer = ask(store, found)
        if "bravo.example" in answer:
            other = Store(path, keeps_memory=False)             # the server, on a connection of its own
            other.erase_person("Bravo", "bravo.example")
            other.close()
        return answer

    monkeypatch.setattr(memory, "_unerased", ask_then_erase)
    assert set(remembered(Store(path))) == set(_STATES) - {"bravo.example"}


def test_the_sweep_and_an_erasure_cover_the_filled_rows(settings):
    def fill(con):
        add_run(con, "old", [lead("ancient.example", "Ancient AB")], days=800)
        add_run(con, "new", [lead("karinlindqvist.example", "Karin Lindqvist Redovisning"),
                             lead("delta.example", "Delta AB")], days=10)

    store = Store(old_workspace(settings.db_path, fill))
    assert set(remembered(store)) == {"ancient.example", "karinlindqvist.example", "delta.example"}
    store.sweep(payload_days=2, result_days=180)                # 730 days of memory, counted from the delivery
    store.erase_person("Karin Lindqvist", "karinlindqvist.example")
    assert list(remembered(store)) == ["delta.example"]


def test_it_is_filled_once(settings):
    path = old_workspace(settings.db_path, a_history)
    store = Store(path)
    assert memory.forget(store, "acme.example")
    store.create_run("after", "https://nordlys.example", {})
    store.update_run("after", status="done", result_json={"leads": [lead("india.example", "India AB")]})
    store.close()

    again = Store(path)
    assert set(remembered(again)) == set(_STATES) - {"acme.example"}


def test_memory_switched_off_waits_and_then_takes_only_what_the_old_version_kept(settings):
    path = old_workspace(settings.db_path, a_history)
    off = Workspaces(dataclasses.replace(settings, memory=False), Hosting())
    store = off.store_for("local")
    assert remembered(store) == {}
    with closing(sqlite3.connect(str(path))) as con:        # a run made later, with the memory still off
        add_run(con, "later", [lead("india.example", "India AB")], days=-1)
        con.commit()

    on = Workspaces(settings, Hosting()).store_for("local")
    assert set(remembered(on)) == set(_STATES)


def test_a_public_scouts_workspace_is_given_no_memory(settings):
    path = old_workspace(settings.data_dir / "ws" / ("a" * 12) / "phiuto.sqlite3", a_history)
    Workspaces(settings, Hosting(mode="public")).store_for("a" * 12)
    assert keys_in(path) == set()


def test_a_command_with_memory_off_leaves_an_old_workspace_unfilled(settings, monkeypatch, capsys):
    path = old_workspace(settings.db_path, a_history)
    env = {"PHIUTO_DATA_DIR": str(settings.data_dir), "PHIUTO_OFFLINE": "1", "PHIUTO_MEMORY": "0"}
    for module in (config, hosting_module):
        monkeypatch.setattr(module, "load_env", lambda: dict(env))

    assert main(["watch", "list"]) == 0
    assert keys_in(path) == set()
    del env["PHIUTO_MEMORY"]
    assert main(["watch", "list"]) == 0
    assert keys_in(path) == set(_STATES)


def test_a_reader_that_cannot_write_leaves_the_old_file_as_it_is(settings):
    path = old_workspace(settings.db_path, a_history)

    def held() -> tuple[list[str], list[str]]:
        with closing(sqlite3.connect(str(path))) as con:
            return ([row[0] for row in con.execute("SELECT name FROM sqlite_master ORDER BY name")],
                    [row[0] for row in con.execute("SELECT key FROM meta ORDER BY key")])

    before = held()
    history.workspace_report(settings.data_dir, "local")
    ReadOnlyStore(path).close()
    assert held() == before


# ── the marks made before the history ────────────────────────────────────────


def test_taking_an_old_mark_back_restores_the_company(settings):
    def fill(con):
        a_history(con)
        add_run(con, "r5", [lead("juliett.example", "Juliett AB")])
        add_run(con, "r6", [lead("juliett.example", "Juliett AB")])
        add_mark(con, "r5", "Juliett AB", "bad_fit", days=20)
        add_mark(con, "r6", "Juliett AB", "won", days=3)

    store = Store(old_workspace(settings.db_path, fill))
    assert marks.withdraw(store, settings, "r1", "lead-Bravo AB")
    assert remembered(store)["bravo.example"]["state"] == "delivered"
    assert marks.withdraw(store, settings, "r5", "lead-Juliett AB")          # not the mark that set the state
    assert remembered(store)["juliett.example"]["state"] == "customer"


def test_marking_an_old_lead_of_a_hosting_platforms_customer_marks_that_customer(settings):
    store = Store(old_workspace(settings.db_path, a_history))
    marks.record(store, settings, "r1", "lead-Echo AB", "won")
    got = remembered(store)
    assert got["echo.wixsite.com"]["state"] == "customer" and "wixsite.com" not in got


# ── old rows that are not what was expected, and two openers at once ─────────


def test_a_damaged_old_row_costs_that_row_only(settings):
    def fill(con):
        add_run(con, "bad1", "not json at all")
        add_run(con, "bad2", json.dumps({"leads": "no list"}))
        add_run(con, "bad3", "[" * 100_000)
        add_run(con, "bad4", [1, None, {"company": None}, {"company": {"domain": 7, "name": ["x"]}},
                              {"company": {"domain": "kilo.example", "name": None}, "buying_group": "x", "person": 4},
                              lead("lima.example", "Lima \ud800 AB")])
        add_run(con, "bad5", [])
        con.execute("UPDATE runs SET result_json=CAST(X'7B22FF' AS TEXT) WHERE id='bad5'")     # not UTF-8
        add_run(con, "good", [lead("delta.example", "Delta AB"), lead("mike.example", "Mike AB")])
        add_mark(con, "good", "Delta AB", "no such mark")
        add_mark(con, "good", "Mike AB", "bad_fit")
        add_mark(con, "no-run", "Nobody AB", "won")
        con.execute("INSERT INTO outcomes VALUES('good','lead-Delta AB2',CAST(X'FF' AS TEXT),?)", (ago(1),))
        con.execute("INSERT INTO outcomes VALUES('good','lead-x','won',5)")

    store = Store(old_workspace(settings.db_path, fill))
    got = remembered(store)
    assert {key: row["state"] for key, row in got.items()} == {
        "delta.example": "delivered", "mike.example": "dismissed", "kilo.example": "delivered",
        "lima.example": "delivered"}


def test_two_openers_at_once_fill_it_once(settings, monkeypatch):
    path = old_workspace(settings.db_path, a_history)
    both_have_read = threading.Barrier(2, timeout=30)
    read, fill = memory._kept_before, memory.fill_from_history
    written: list[int] = []
    failed: list[BaseException] = []

    def read_then_wait(*args):
        found = read(*args)
        both_have_read.wait()
        return found

    monkeypatch.setattr(memory, "_kept_before", read_then_wait)
    monkeypatch.setattr(memory, "fill_from_history", lambda store: written.append(fill(store)))

    def open_it():
        try:
            Store(path).close()
        except BaseException as exc:  # noqa: BLE001 — a thread's failure has to reach the test
            failed.append(exc)

    openers = [threading.Thread(target=open_it) for _ in range(2)]
    for thread in openers:
        thread.start()
    for thread in openers:
        thread.join(60)
    assert not failed and sorted(written) == [0, len(_STATES)]
    assert keys_in(path) == set(_STATES)


def test_an_opener_that_finds_the_file_locked_still_opens_and_a_later_one_fills_it(settings):
    path = old_workspace(settings.db_path, a_history)
    Store(path, keeps_memory=False).close()                 # the tables are made, the memory is still owed
    with closing(sqlite3.connect(str(path), isolation_level=None)) as holder:
        holder.execute("BEGIN IMMEDIATE")                   # as a process still filling it holds the file
        store = Store(path)                                 # waits out the busy timeout, then opens all the same
        assert remembered(store) == {}
        holder.execute("ROLLBACK")
    store.close()
    assert set(remembered(Store(path))) == set(_STATES)


# ── the audit actions the legal drafts list ──────────────────────────────────

# action → how the privacy notice (A.1) and the processor terms (§10) name it
_AUDITED = {
    "user.signed_up": ("signed up", "sign-up"),
    "user.logged_in": ("signed in", "sign-in"),
    "user.logged_out": ("signed out", "sign-out"),
    "user.password_changed": ("password changed", "password change"),
    "user.password_reset": ("password reset", "change and reset"),
    "reset.issued": ("reset link issued", "reset links"),
    "invite.created": ("invitation created", "invitations issued"),
    "workspace.updated": ("workspace updated", "workspace updates"),
    "workspace.exported": ("workspace exported", "exports"),
    "workspace.disabled": ("workspace disabled", "disabling"),
    "workspace.enabled": ("enabled or deleted", "enabling"),
    "workspace.deleted": ("enabled or deleted", "enabling and deletion"),
    "document.uploaded": ("document uploaded", "document uploads"),
    "document.transcribed": ("transcribed", "transcriptions"),
    "document.deleted": ("or deleted (document id", "deletions"),
    "run.started": ("run started", "run starts"),
    "run.continued": ("run continued", "continuations"),
    "strategy.approved": ("playbook approved", "playbook approvals"),
    "person.erased": ("a person erased", "erasures"),
    "erasure.removed": ("suppression lifted", "suppressions lifted"),
    control.PUBLIC_DELETED: ("public scout deleted", "public scouts deleted"),
}


def audited_actions() -> set[str]:
    """Every action the code writes to the audit table: the last argument but one of each ``audit(…)`` call."""
    found: set[str] = set()
    for source in (REPO_ROOT / "backend" / "phiuto").rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "audit"):
                continue
            action = node.args[-2]
            if isinstance(action, ast.Constant):
                found.add(action.value)
            elif isinstance(action, ast.JoinedStr):                        # ``admin disable`` / ``admin enable``
                found.update(("workspace.disabled", "workspace.enabled"))
            elif isinstance(action, ast.Name) and action.id == "PUBLIC_DELETED":
                found.add(control.PUBLIC_DELETED)
            else:
                assert isinstance(action, ast.Name) and action.id == "action", ast.dump(action)     # passed through
    return found


def test_the_legal_drafts_list_every_action_the_audit_table_records():
    assert audited_actions() == set(_AUDITED)
    legal = REPO_ROOT / "docs" / "legal"
    notice = (legal / "privacy-notice.DRAFT.md").read_text(encoding="utf-8")
    terms = (legal / "processor-terms.DRAFT.md").read_text(encoding="utf-8")
    listed = next(line for line in notice.splitlines() if line.startswith("| **Audit entries**"))
    section = " ".join(terms.split("\n## 10.", 1)[1].split("\n## 11.", 1)[0].split())
    annex = next(line for line in terms.splitlines() if line.startswith("| 11 |"))
    missing = [(action, where) for action, (in_notice, in_terms) in _AUDITED.items()
               for where, text, said in (("notice", listed, in_notice), ("terms §10", section, in_terms),
                                         ("annex row 11", annex, f"`{action}`")) if said not in text]
    assert missing == []
