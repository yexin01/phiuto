"""The feature-table registry (``phiuto/tables.py``, docs/adr/0030): a table declared there is created, swept, exported
and erased by the store, and an entry that leaves any of that undecided is refused before a workspace opens."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from phiuto import tables
from phiuto.store import Store, _OWN_TABLES
from phiuto.tables import FeatureTable

NOW = datetime(2027, 6, 1, tzinfo=timezone.utc)


def _stamp(days_ago: int) -> str:
    return (NOW - timedelta(days=days_ago)).isoformat(timespec="seconds")


def _table(name: str, retention: str, **more) -> FeatureTable:
    ddl = (f"CREATE TABLE IF NOT EXISTS {name} (run_id TEXT NOT NULL DEFAULT '', company TEXT NOT NULL, "
           "ts TEXT NOT NULL, note_json TEXT NOT NULL DEFAULT '{}')")
    fields = {"owner": "test", "holds": "one row per company, for this test", "exported": True,
              "erase_note": "keyed by a company's domain; holds no words anybody wrote", **more}
    return FeatureTable(name=name, ddl=ddl, retention=retention, **fields)


@pytest.fixture
def registry(monkeypatch):
    """Registers tables for one test: the store reads the registry at call time."""
    def register(*entries: FeatureTable) -> None:
        monkeypatch.setattr(tables, "FEATURE_TABLES", tuple(entries))
    return register


def test_the_registry_as_shipped_is_sound_and_takes_none_of_the_stores_own_names():
    assert tables.check() == []
    assert not {t.name for t in tables.registered()} & _OWN_TABLES
    assert {"runs", "payloads", "outcomes", "bookings"} <= _OWN_TABLES


def test_every_shipped_table_exists_in_a_new_workspace_with_the_columns_its_rules_name(store):
    for table in tables.registered():
        columns = {row["name"] for row in store.rows(f"PRAGMA table_info({table.name})")}
        assert columns, table.name
        if table.retention == "run":
            assert table.run_column in columns, table.name
        if table.retention in ("result", "payload", "days"):
            assert table.ts_column in columns, table.name
        assert set(table.added_columns) <= columns, table.name


@pytest.mark.parametrize("change, said", [
    ({"name": "Bad-Name"}, "not a plain lower-case table name"),
    ({"ddl": "CREATE TABLE other (x TEXT)"}, "does not create it"),
    ({"holds": " "}, "must both be said"),
    ({"retention": "forever"}, "is not one of"),
    ({"retention": "days"}, "keep_days goes with"),
    ({"keep_days": 30}, "keep_days goes with"),
    ({"erase_note": ""}, "give an erase hook or an erase_note"),
    ({"erase": lambda db, scrub, domains: 0}, "give an erase hook or an erase_note"),
    ({"ts_column": "ts; DROP TABLE runs"}, "plain column names"),
])
def test_an_entry_that_leaves_something_undecided_is_refused(change, said):
    entry = _table("probe", "result")
    broken = FeatureTable(**{**entry.__dict__, **change})
    assert any(said in problem for problem in broken.problems()), broken.problems()
    assert entry.problems() == []


def test_a_name_declared_twice_or_taken_from_the_store_stops_the_workspace_from_opening(settings, registry):
    registry(_table("probe", "result"), _table("probe", "standing"))
    assert tables.check() == ["probe is declared twice"]
    with pytest.raises(RuntimeError, match="declared twice"):
        Store(settings.db_path)
    registry(_table("outcomes", "standing"))
    with pytest.raises(RuntimeError, match="one of the store's own tables"):
        Store(settings.db_path)


def test_the_sweep_takes_each_table_by_the_rule_its_entry_declares(settings, registry):
    registry(_table("by_run", "run"), _table("by_result", "result"), _table("by_payload", "payload"),
             _table("by_days", "days", keep_days=30), _table("kept", "standing"))
    store = Store(settings.db_path)
    for run_id, age in (("old", 181), ("new", 2)):
        store.create_run(run_id, "https://nordlys.example", {})
        store.update_run(run_id, status="done", result_json={"leads": []})
        store.write("UPDATE runs SET created_at=? WHERE id=?", (_stamp(age), run_id))
        store.write("INSERT INTO by_run(run_id,company,ts) VALUES(?,?,?)", (run_id, "a.example", _stamp(age)))
    for name in ("by_result", "by_payload", "by_days", "kept"):
        for age in (200, 40, 20, 1):
            store.write(f"INSERT INTO {name}(company,ts) VALUES(?,?)", (f"c{age}.example", _stamp(age)))

    swept = store.sweep(payload_days=14, result_days=180, now=NOW)

    assert {name: swept.get(name) for name in ("by_run", "by_result", "by_payload", "by_days", "kept")} == {
        "by_run": 1, "by_result": 1, "by_payload": 3, "by_days": 2, "kept": None}
    assert [r["run_id"] for r in store.rows("SELECT run_id FROM by_run")] == ["new"]
    assert len(store.rows("SELECT 1 FROM kept")) == 4
    # a second sweep finds nothing, and says nothing about the tables
    assert not {"by_run", "by_result", "by_payload", "by_days"} & set(store.sweep(payload_days=14, result_days=180, now=NOW))


def test_the_owners_download_carries_exactly_the_tables_that_say_so(settings, registry):
    registry(_table("shown", "standing"), _table("hidden", "standing", exported=False))
    store = Store(settings.db_path)
    for name in ("shown", "hidden"):
        store.write(f"INSERT INTO {name}(company,ts) VALUES('a.example',?)", (_stamp(1),))
    exported = store.export_all()
    assert [row["company"] for row in exported["shown"]] == ["a.example"]
    assert "hidden" not in exported
    json.dumps(exported)        # the download is one JSON file


def test_a_long_table_is_downloaded_whole_and_a_page_at_a_time(settings, registry):
    registry(_table("shown", "standing"))
    store = Store(settings.db_path)
    for i in range(7):
        store.write("INSERT INTO shown(company,ts) VALUES(?,?)", (f"c{i}.example", _stamp(1)))
    store.write("DELETE FROM shown WHERE company IN ('c2.example','c3.example','c4.example')")      # a gap of a whole page
    assert [row["company"] for row in store._export_rows("shown", page=2)] == [f"c{i}.example" for i in (0, 1, 5, 6)]


def test_an_erasure_reaches_a_table_that_can_carry_somebodys_words_and_only_through_its_hook(settings, registry):
    def erase(db, scrub, domains):
        changed = 0
        for row in db.execute("SELECT rowid AS id, company, note_json FROM worded").fetchall():
            cleaned = json.dumps(scrub(json.loads(row["note_json"])), ensure_ascii=False)
            if cleaned != row["note_json"]:
                db.execute("UPDATE worded SET note_json=? WHERE rowid=?", (cleaned, row["id"]))
                changed += 1
        seen.append(set(domains))
        return changed

    seen: list[set[str]] = []
    registry(_table("worded", "standing", erase=erase, erase_note=""), _table("plain", "standing"))
    store = Store(settings.db_path)
    note = json.dumps({"note": "Ask for Karin Lindqvist-Testperson at the front desk"})
    for name in ("worded", "plain"):
        store.write(f"INSERT INTO {name}(company,ts,note_json) VALUES('hallsta-verkstad.example',?,?)", (_stamp(1), note))

    store.erase_person("Karin Lindqvist-Testperson", "hallsta-verkstad.example")

    assert "Karin" not in store.row("SELECT note_json FROM worded")["note_json"]
    assert store.row("SELECT note_json FROM plain")["note_json"] == note       # it said nobody is in it; nothing looked
    assert seen and "hallsta-verkstad.example" in seen[0]
    ledger = [e for e in store.events_after("workspace", 0) if e["kind"] == "erasure_applied"]
    assert ledger[-1]["data"]["feature_rows"] == 1


def test_a_column_added_later_reaches_a_workspace_written_before_it(settings, registry):
    registry(_table("grown", "standing"))
    Store(settings.db_path).close()
    registry(_table("grown", "standing", added_columns={"seen_count": "INTEGER NOT NULL DEFAULT 0"}))
    store = Store(settings.db_path)
    store.write("INSERT INTO grown(company,ts) VALUES('a.example',?)", (_stamp(1),))
    assert store.row("SELECT seen_count FROM grown")["seen_count"] == 0
    with store.tx() as db:
        db.execute("UPDATE grown SET seen_count=seen_count+1")
    assert store.row("SELECT seen_count FROM grown")["seen_count"] == 1
