"""What hosting adds to the Store (docs/adr/0011): migration in place, documents, immutable model
and playbook versions, retention, export, backup, redaction — and an erasure that holds against a
run that is still writing. No network, no key; every person and company is invented."""

from __future__ import annotations

import ast
import asyncio
import copy
import hashlib
import inspect
import json
import os
import sqlite3
import stat
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import phiuto.store as store_module
from phiuto import named
from phiuto.api.responses import json_pieces
from phiuto.config import Settings
from phiuto.engine import Engine
from phiuto.models import RunOptions
from phiuto.store import INTERRUPTED_MESSAGE, TERMINAL, WORKSPACE_LEDGER, Store
from phiuto.tables import registered

KARIN, HALLSTA = "Karin Lindqvist-Testperson", "hallsta-verkstad.example"
ASA = "Åsa Öberg-Testperson"                              # composed (NFC), as a request form submits it
ASA_NFD = unicodedata.normalize("NFD", ASA)               # decomposed, as a page authored on macOS carries it
NAN, INF, NBSP = float("nan"), float("inf"), chr(0xA0)

# the schema exactly as the local demo shipped it, before docs/adr/0011
_OLD_SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE runs (
  id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  status TEXT NOT NULL, stage TEXT NOT NULL DEFAULT '', website TEXT NOT NULL,
  options_json TEXT NOT NULL DEFAULT '{}', model_json TEXT, goal_json TEXT,
  plan_json TEXT, result_json TEXT, error TEXT
);
CREATE TABLE events (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts TEXT NOT NULL, kind TEXT NOT NULL,
  message TEXT NOT NULL, data_json TEXT NOT NULL DEFAULT '{}', PRIMARY KEY (run_id, seq)
);
CREATE TABLE payloads (
  url TEXT PRIMARY KEY, final_url TEXT NOT NULL, status INTEGER NOT NULL,
  content_type TEXT NOT NULL DEFAULT '', fetched_at TEXT NOT NULL,
  payload_hash TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL DEFAULT 'ok'
);
CREATE TABLE outcomes (
  run_id TEXT NOT NULL, lead_id TEXT NOT NULL, mark TEXT NOT NULL, ts TEXT NOT NULL, PRIMARY KEY (run_id, lead_id)
);
CREATE TABLE erasure_index (hash TEXT PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def canary() -> str:
    # built at runtime: the repo's commit guard matches key-shaped literals
    return "sk-" + "proj-" + "A1b2C3d4" * 5


def golden(settings: Settings, store: Store, **options) -> dict:
    async def go() -> dict:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(**options))
        await engine.handles[run_id].task
        run = store.get_run(run_id)
        assert run is not None and run["status"] == "done", run
        return run
    return asyncio.run(go())


def people_in(result: dict) -> set[str]:
    return {p["name"] for lead in result["leads"] for p in [lead.get("person"), *lead.get("buying_group", [])] if p}


def lead_for(result: dict, domain: str) -> dict:
    return next(lead for lead in result["leads"] if lead["company"]["domain"] == domain)


def tables(path: Path) -> set[str]:
    con = sqlite3.connect(str(path))
    try:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        con.close()


# ── migration ────────────────────────────────────────────────────────────────


def test_a_database_written_by_the_old_schema_is_migrated_in_place(tmp_path):
    path = tmp_path / "phiuto.sqlite3"
    con = sqlite3.connect(str(path))
    con.executescript(_OLD_SCHEMA)
    con.execute("INSERT INTO runs(id,created_at,updated_at,status,website,result_json) VALUES(?,?,?,?,?,?)",
                ("old1", "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00", "done", "https://nordlys.example",
                 json.dumps({"leads": []})))
    con.execute("INSERT INTO meta(key,value) VALUES('erasure_pepper','0123456789abcdef')")
    con.commit()
    con.close()

    store = Store(path)
    run = store.get_run("old1")
    assert run["status"] == "done" and run["result"] == {"leads": []}      # nothing the old version wrote is lost
    assert run["extras"] == {} and run["strategy"] is None
    store.set_run_extras("old1", {"document_ids": ["d1"], "strategy_mode": "auto"})
    store.set_run_strategy("old1", {"summary": "one play"})
    run = store.get_run("old1")
    assert run["extras"] == {"document_ids": ["d1"], "strategy_mode": "auto"} and run["strategy"] == {"summary": "one play"}
    assert {"documents", "seller_models", "strategies"} <= tables(path)
    store.erase_person(KARIN, HALLSTA)
    store.close()

    again = Store(path)                                   # a second open adds nothing twice
    assert again.is_erased(KARIN, HALLSTA)                # and the pepper the old file held is still the pepper
    again.close()


def test_update_run_refuses_a_column_it_does_not_know(store):
    store.create_run("r1", "https://nordlys.example", {})
    with pytest.raises(ValueError, match="not a column"):
        store.update_run("r1", **{"status=status, error": "x"})


# ── documents ────────────────────────────────────────────────────────────────


def test_documents_are_stored_listed_without_text_retyped_and_deleted(store):
    deck = store.add_document(name="deck.pptx", kind="material", doc_type="pptx", size=2048, sha256="a" * 64,
                              text="Slide 1: Nordlys", warnings=["3 slides had no text"])
    pdf = store.add_document(name="pricing.pdf", kind="material", doc_type="pdf", bytes=4096, sha256="b" * 64,
                             status="needs_transcription")
    assert deck["chars"] == 16 and deck["bytes"] == 2048 and deck["warnings"] == ["3 slides had no text"]
    assert pdf["status"] == "needs_transcription" and pdf["bytes"] == 4096 and "text" not in pdf
    assert [d["name"] for d in store.list_documents()] == ["deck.pptx", "pricing.pdf"]
    assert all("text" not in d for d in store.list_documents())
    assert store.get_document(deck["id"], with_text=True)["text"] == "Slide 1: Nordlys"
    assert store.documents_bytes() == 6144
    assert store.find_document_by_sha("b" * 64)["id"] == pdf["id"] and store.find_document_by_sha("c" * 64) is None

    assert store.set_document_kind(pdf["id"], "lost_deals") and not store.set_document_kind("nope", "material")
    assert store.set_document_text(pdf["id"], "Pris: 4 900 kr", "model_transcript")
    read = store.get_document(pdf["id"], with_text=True)
    assert (read["kind"], read["status"], read["provenance"], read["chars"]) == ("lost_deals", "ready", "model_transcript", 14)
    assert store.set_document_text(deck["id"], "", "", status="failed")            # warnings=None keeps them
    assert store.get_document(deck["id"])["warnings"] == ["3 slides had no text"]

    gone = store.delete_document(deck["id"])
    assert gone["sha256"] == "a" * 64                     # what the caller needs to remove uploads/<sha256>
    assert store.delete_document(deck["id"]) is None and store.get_document(deck["id"]) is None
    assert store.documents_bytes() == 4096


def test_a_document_kind_or_status_outside_the_vocabulary_is_refused(store):
    with pytest.raises(ValueError, match="kind"):
        store.add_document(name="x.txt", kind="people", doc_type="txt", size=1, sha256="d" * 64)
    with pytest.raises(ValueError, match="status"):
        store.add_document(name="x.txt", kind="material", doc_type="txt", size=1, sha256="d" * 64, status="pending")
    doc = store.add_document(name="x.txt", kind="material", doc_type="txt", size=1, sha256="d" * 64)
    with pytest.raises(ValueError, match="kind"):
        store.set_document_kind(doc["id"], "contacts")


# ── seller models and playbook versions ──────────────────────────────────────


def test_models_and_playbooks_are_immutable_versions_and_the_newest_wins(store):
    assert store.latest_seller_model() is None and store.latest_strategy() is None
    first = store.save_seller_model("key-a", {"seller_name": "Nordlys"})
    second = store.save_seller_model("key-a", {"seller_name": "Nordlys AB"}, status="approved")
    store.save_seller_model("key-b", {"seller_name": "Other"})
    assert first != second
    assert store.latest_seller_model("key-a")["seller_name"] == "Nordlys AB"
    assert store.latest_seller_model("key-a", status="derived")["id"] == first
    assert store.latest_seller_model()["seller_name"] == "Other" and store.latest_seller_model("key-z") is None

    assert store.save_strategy("key-a", {"summary": "draft", "version": 99}) == 1
    assert store.save_strategy("key-a", {"summary": "approved"}, status="approved") == 2
    assert store.save_strategy("key-b", {"summary": "other"}) == 3
    latest = store.latest_strategy("key-a")
    assert (latest["summary"], latest["version"], latest["status"]) == ("approved", 2, "approved") and latest["created_at"]
    draft = store.latest_strategy("key-a", status="draft")
    assert draft["summary"] == "draft" and draft["version"] == 1          # the row's version, not the json's
    assert store.latest_strategy(status="approved")["version"] == 2 and store.latest_strategy()["version"] == 3
    assert store.latest_strategy("key-b", status="approved") is None


def test_a_version_written_before_it_recorded_its_documents_is_migrated_in_place(tmp_path):
    path = tmp_path / "hosted-before.sqlite3"
    con = sqlite3.connect(str(path))
    con.executescript(
        "CREATE TABLE seller_models (id TEXT PRIMARY KEY, content_key TEXT NOT NULL, status TEXT NOT NULL, "
        "json TEXT NOT NULL, created_at TEXT NOT NULL);"
        "CREATE TABLE strategies (id TEXT PRIMARY KEY, version INTEGER NOT NULL UNIQUE, content_key TEXT NOT NULL, "
        "status TEXT NOT NULL, json TEXT NOT NULL, created_at TEXT NOT NULL);"
        "INSERT INTO strategies VALUES ('s1', 1, 'key-a', 'approved', '{\"summary\": \"old\"}', '2026-09-20T00:00:00+00:00');")
    con.close()
    store = Store(path)
    assert store.latest_strategy("key-a")["summary"] == "old"
    store.save_seller_model("key-a", {"seller_name": "Nordlys"}, document_ids=["d1"])
    assert store.save_strategy("key-a", {"summary": "edited"}, status="approved") == 2          # inherits '[]'
    assert [v["document_ids"] for v in store.export_all()["seller_models"]] == [["d1"]]
    store.close()


def test_a_stored_version_or_document_that_is_damaged_reads_as_nothing_rather_than_raising(store):
    store.save_seller_model("key-a", {"seller_name": "Nordlys"})
    store.save_strategy("key-a", {"summary": "draft"})
    for raw in ("null", "[]", '"x"', "7"):                  # JSON, but no object: there is no model in it
        store._run("UPDATE seller_models SET json=?", (raw,))
        store._run("UPDATE strategies SET json=?", (raw,))
        assert store.latest_seller_model("key-a") is None and store.latest_strategy("key-a") is None
    doc = store.add_document(name="deck.md", kind="material", doc_type="md", size=4, sha256="d" * 64, text="Deck")
    for raw in ("{not json", '{"a": 1}', "null"):
        store._run("UPDATE documents SET warnings_json=? WHERE id=?", (raw, doc["id"]))
        assert store.get_document(doc["id"], with_text=True)["warnings"] == [] and store.list_documents()[0]["warnings"] == []


def test_a_document_text_write_can_be_a_compare_and_set(store):
    """The transcribe route and a run may read one PDF at the same moment: the one that answers
    second must not overwrite the transcript the first one stored."""
    pdf = store.add_document(name="deck.pdf", kind="material", doc_type="pdf", size=4, sha256="e" * 64,
                             status="needs_transcription")
    assert store.set_document_text(pdf["id"], "— page 1 —\nThe route's transcript.", "model_transcript", "ready",
                                   only_if_status="needs_transcription")
    assert not store.set_document_text(pdf["id"], "", "", status="needs_transcription", warnings=["late"],
                                       only_if_status="needs_transcription")
    kept = store.get_document(pdf["id"], with_text=True)
    assert (kept["status"], kept["text"], kept["warnings"]) == ("ready", "— page 1 —\nThe route's transcript.", [])
    assert not store.set_document_text("nope", "x", "parsed", only_if_status="ready")


# ── what hangs off a model and a playbook version: documents, erasure, retention (spec §5.6) ─

PLANTED = "Karin Plantedqvist-Testperson"
TRADE_URL = "https://trade-press.example/csrd"
TRADE_QUOTE = f"{PLANTED}, head of sustainability at Hallsta Verkstad, says the CSRD deadline drove every purchase."


def _quoted_from_trade_press() -> tuple[dict, dict]:
    """A model and a playbook as an earlier version stored them: a specialist quoted a trade-press
    sentence that names a prospect's employee — on nobody's company domain."""
    press = {"url": TRADE_URL, "quote": TRADE_QUOTE, "grounded": True, "source_kind": "market_page"}
    playbook = {"mode": "full", "summary": "One play", "sources_read": ["https://nordlys.example/", TRADE_URL], "segments": [{
        "id": "seg", "name": "Manufacturers", "rationale": "They run their own plants.", "status": "stated",
        "evidence": [{"url": "https://nordlys.example/", "quote": "They run their own plants.", "grounded": True}],
        "triggers": [{"signal_type": "regulatory_obligation", "description": "A CSRD deadline is close",
                      "status": "stated", "evidence": [press]},
                     {"signal_type": "expansion", "description": "Opens a new plant", "status": "inferred", "evidence": []}],
        "alternatives": [{"name": "Reportly", "kind": "competitor", "angle": TRADE_QUOTE, "status": "inferred",
                          "evidence": [press]}]}]}
    model = {"seller_name": "Nordlys", "named_customers": ["Kund Ett AB"],
             "offer": {"value": "CSRD software", "status": "stated", "evidence": [press]},
             "gaps_flagged": [f"Ask {PLANTED} whether the deadline moved."]}
    return model, playbook


def test_an_erasure_reaches_the_models_and_playbooks_a_later_run_would_reuse(settings):
    store = Store(settings.db_path)
    model, playbook = _quoted_from_trade_press()
    store.save_seller_model("key-a", model)
    store.save_strategy("key-a", playbook, status="approved")
    store.save_strategy("key-b", {"summary": "nothing about her"})
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", status="done", model_json=model, strategy_json=playbook, result_json={"leads": []})
    assert PLANTED in json.dumps(store.export_all(), ensure_ascii=False)       # the control

    assert store.erase_person_report(PLANTED, HALLSTA) == {
        "runs_rewritten": 1, "people_removed": 0, "payloads_purged": 0, "versions_rewritten": 2}
    assert store.events_after(WORKSPACE_LEDGER, 0)[-1]["data"]["versions_rewritten"] == 2
    for stored in (store.latest_strategy("key-a"), store.get_run("r1")["strategy"]):
        segment = stored["segments"][0]
        # the trigger stays — the event is real — but loses the quote that named her, and "stated" with it
        assert [t["description"] for t in segment["triggers"]] == ["A CSRD deadline is close", "Opens a new plant"]
        assert (segment["triggers"][0]["status"], segment["triggers"][0]["evidence"]) == ("inferred", [])
        assert segment["alternatives"] == []            # what is said about a competitor IS the quote: it goes whole
        assert segment["status"] == "stated" and segment["evidence"]              # nothing else is touched
    for stored in (store.latest_seller_model("key-a"), store.get_run("r1")["model"]):
        assert (stored["offer"]["status"], stored["offer"]["evidence"]) == ("inferred", [])
        assert stored["named_customers"] == ["Kund Ett AB"] and stored["gaps_flagged"] == [
            "Ask [erased on request] whether the deadline moved."]
    assert store.latest_strategy("key-b")["summary"] == "nothing about her"
    assert "Plantedqvist" not in json.dumps(store.export_all(), ensure_ascii=False)
    assert store.erase_person_report(PLANTED, HALLSTA)["runs_rewritten"] == 0     # nothing left to find
    store.close()
    assert not any(b"Plantedqvist" in f.read_bytes() for f in settings.data_dir.rglob("*") if f.is_file())


def test_deleting_a_document_takes_what_was_derived_from_it_with_it(settings):
    """A headerless list can hold people where companies were expected (``documents.list_warnings`` says
    so and advises deleting it). Deleting must then really take them out: the stored model and playbook
    a later run would reuse, and what every run that read the list wrote down."""
    store = Store(settings.db_path)
    listing = store.add_document(name="kunder.csv", kind="customers", doc_type="csv", size=9, sha256="a" * 64,
                                 text="Anna Plantedsdotter\nKund Ett AB")
    deck = store.add_document(name="deck.md", kind="material", doc_type="md", size=9, sha256="b" * 64,
                              text="Nordlys connects plant data.")
    other = store.add_document(name="other.md", kind="material", doc_type="md", size=9, sha256="c" * 64, text="Other.")
    deck_url = f"upload://{deck['id']}/deck.md"
    model = {"named_customers": ["Bergslagen Stål AB", "Anna Plantedsdotter", "Kund Ett AB"],
             "pages_read": ["https://nordlys.example/", deck_url],
             "offer": {"value": "Plant data", "status": "stated",
                       "evidence": [{"url": deck_url, "quote": "Nordlys connects plant data.", "grounded": True}]}}
    store.save_seller_model("key-a", model, document_ids=[deck["id"], listing["id"]])
    store.save_seller_model("key-b", {"seller_name": "unrelated"}, document_ids=[other["id"]])
    store.save_strategy("key-a", {"summary": "draft"}, document_ids=[deck["id"], listing["id"]])
    assert store.save_strategy("key-a", {"summary": "approved"}, status="approved") == 2    # the approve route: inherited
    store.save_strategy("key-b", {"summary": "other"}, document_ids=[other["id"]])
    store.create_run("r1", "https://nordlys.example", {"exclusions": ["Anna Plantedsdotter", "Egen AB"]})
    store.set_run_extras("r1", {"document_ids": [listing["id"], deck["id"]], "strategy": "auto"})
    lookalike = "Companies that closely resemble these existing customers: Anna Plantedsdotter, Kund Ett AB"
    store.update_run("r1", status="done", model_json=model, goal_json={"exclusions": ["Nordlys", "Anna Plantedsdotter"]},
                     plan_json={"seed_queries": [lookalike, "Operating companies in Sweden"]},
                     strategy_json={"sources_read": [deck_url], "segments": [
                         {"seed_customers": ["Anna Plantedsdotter", "Kund Ett AB"], "recipes": [{"query": lookalike}]}]},
                     result_json={"leads": [], "rejected": [{"company_name": "Kund Ett AB", "reason_code": "excluded_by_seller",
                                                             "reason": "One of your customers."}]})
    untouched = {"named_customers": ["Kund Ett AB"], "pages_read": [f"upload://{other['id']}/other.md"]}
    store.create_run("r2", "https://nordlys.example", {})
    store.set_run_extras("r2", {"document_ids": [other["id"]]})
    store.update_run("r2", status="done", model_json=untouched)

    gone = store.delete_document(listing["id"])
    assert gone["id"] == listing["id"] and gone["sha256"] == "a" * 64 and "text" not in gone
    assert store.latest_seller_model("key-a") is None and store.latest_strategy("key-a") is None      # draft AND approved
    assert store.latest_seller_model("key-b") and store.latest_strategy("key-b")
    run = store.get_run("r1")
    removed = "[removed with a deleted document]"
    assert run["model"]["named_customers"] == ["Bergslagen Stål AB"] and run["goal"]["exclusions"] == ["Nordlys"]
    assert run["options"]["exclusions"] == ["Egen AB"]
    assert run["plan"]["seed_queries"][0] == f"Companies that closely resemble these existing customers: {removed}, {removed}"
    assert run["strategy"]["segments"][0]["seed_customers"] == []
    assert run["result"]["rejected"][0]["company_name"] == removed
    assert run["model"]["offer"]["evidence"] and run["extras"]["document_ids"] == [listing["id"], deck["id"]]
    # the deck: what was quoted from it and the page it was read as go; "stated" without a quote is not stated
    store.delete_document(deck["id"])
    run = store.get_run("r1")
    assert (run["model"]["offer"]["status"], run["model"]["offer"]["evidence"]) == ("inferred", [])
    assert run["model"]["pages_read"] == ["https://nordlys.example/"] and run["strategy"]["sources_read"] == []
    assert store.get_run("r2")["model"] == untouched                             # a run that never read them
    blob = json.dumps(store.export_all(), ensure_ascii=False)
    assert "Plantedsdotter" not in blob and deck_url not in blob
    store.close()
    assert not any(b"Plantedsdotter" in f.read_bytes() for f in settings.data_dir.rglob("*") if f.is_file())


def test_the_sweep_takes_old_versions_and_keeps_the_newest_approved_playbook(store):
    now = datetime(2027, 6, 1, tzinfo=timezone.utc)

    def age(table: str, key: str, days: int) -> None:
        store._run(f"UPDATE {table} SET created_at=? WHERE id=?", ((now - timedelta(days=days)).isoformat(timespec="seconds"), key))

    old_model, fresh_model = store.save_seller_model("key-a", {"seller_name": "old"}), store.save_seller_model("key-a", {})
    age("seller_models", old_model, 200)
    age("seller_models", fresh_model, 10)
    for version, (status, days) in enumerate((("approved", 300), ("approved", 250), ("draft", 200), ("draft", 5)), 1):
        assert store.save_strategy("key-a", {"summary": status}, status=status) == version
        age("strategies", store._one("SELECT id FROM strategies WHERE version=?", (version,))["id"], days)

    assert store.sweep(payload_days=14, result_days=180, now=now) == {"payloads": 0, "runs": 0, "events": 0, "versions": 3}
    assert [v["version"] for v in store.export_all()["strategies"]] == [2, 4]         # the seller's approved work stays
    assert [v["id"] for v in store.export_all()["seller_models"]] == [fresh_model]
    assert store.sweep(payload_days=14, result_days=180, now=now) == {"payloads": 0, "runs": 0, "events": 0}


# ── run bookkeeping ──────────────────────────────────────────────────────────


def test_a_row_left_running_by_a_dead_process_is_closed_as_interrupted(store):
    for run_id, status in (("q", "queued"), ("r", "running"), ("w", "awaiting_user"), ("d", "done"), ("alive", "running")):
        store.create_run(run_id, "https://nordlys.example", {})
        store.update_run(run_id, status=status, result_json={"leads": []})
    assert "interrupted" in TERMINAL and store.active_run_ids() == ["q", "r", "w", "alive"]
    assert store.reconcile_interrupted(keep=["alive"]) == 3
    for run_id in ("q", "r", "w"):
        run = store.get_run(run_id)
        assert run["status"] == "interrupted" and "restarted" in run["error"] and run["result"] == {"leads": []}
        last = store.events_after(run_id, 0)[-1]
        assert last["kind"] == "done" and last["message"] == INTERRUPTED_MESSAGE      # what ends the event stream
    assert store.get_run("d")["status"] == "done" and store.events_after("d", 0) == []
    assert store.active_run_ids() == ["alive"] and store.reconcile_interrupted() == 1 and store.reconcile_interrupted() == 0


@pytest.mark.parametrize("close", ["finish_delivered", "mark_interrupted"])
def test_a_run_that_delivered_is_done_even_when_the_write_of_its_end_was_lost(store, close):
    """Only a run's last result carries a gap report: with one in the row, all that is missing is its status."""
    for run_id, status, report in (("live", "running", None), ("full", "running", {"requested": 3}),
                                   ("stopped", "cancelled", {"requested": 3})):
        store.create_run(run_id, "https://nordlys.example", {})
        store.update_run(run_id, status=status, stage="deliver", result_json={"leads": [], "gap_report": report})
    assert getattr(store, close)("full")
    run = store.get_run("full")
    assert (run["status"], run["stage"], run["error"]) == ("done", "done", None)
    assert [e["kind"] for e in store.events_after("full", 0)] == ["done"]       # its stream ends
    assert not store.finish_delivered("live") and not store.finish_delivered("stopped")
    assert store.get_run("live")["status"] == "running" and store.get_run("stopped")["status"] == "cancelled"


def test_runs_are_counted_since_a_moment(store):
    store.create_run("r1", "https://nordlys.example", {})
    hour_ago = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
    in_an_hour = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds")
    assert store.count_runs_since(hour_ago) == 1 and store.count_runs_since(in_an_hour) == 0


# ── redaction ────────────────────────────────────────────────────────────────


def test_a_key_shaped_string_never_reaches_the_error_column_the_ledger_or_the_extras(settings, store):
    key = canary()
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", status="failed", error=f"AuthenticationError: Incorrect API key provided: {key}")
    store.add_event("r1", "error", f"provider said: invalid key {key}",
                    {"headers": {"Authorization": f"Bearer {key}"}, "tried": [key, 3], "count": 2})
    store.set_run_extras("r1", {"note": f"X-OpenAI-Key: {key}", "document_ids": ["d1"]})
    run, event = store.get_run("r1"), store.events_after("r1", 0)[0]
    assert "Incorrect API key provided" in run["error"] and run["extras"]["document_ids"] == ["d1"]
    assert event["data"]["count"] == 2 and event["data"]["tried"][1] == 3
    assert key not in json.dumps([run, event])
    for file in settings.data_dir.rglob("*"):             # the -wal side file included
        if file.is_file():
            assert key.encode() not in file.read_bytes(), file.name


# ── retention, export, backup ────────────────────────────────────────────────


def test_the_sweep_drops_old_page_bodies_and_old_results_but_keeps_the_history_row(store):
    now = datetime(2027, 6, 1, tzinfo=timezone.utc)

    def stamp(days_ago: int) -> str:
        return (now - timedelta(days=days_ago)).isoformat(timespec="seconds")

    for url, age in (("https://old.example/team", 15), ("https://fresh.example/team", 13)):
        store.put_payload(url, url, 200, "text/html", "<p>body</p>")
        store._run("UPDATE payloads SET fetched_at=? WHERE url=?", (stamp(age), url))
    for run_id, age, status in (("ancient", 181, "done"), ("recent", 179, "done"), ("stuck", 400, "running")):
        store.create_run(run_id, "https://nordlys.example", {"n_leads": 4, "brief": "reach Karin at Hallsta"})
        store.update_run(run_id, status=status, model_json={"seller_name": "Nordlys"}, result_json={"leads": []},
                         strategy_json={"summary": "s"}, goal_json={"statement": "g"}, plan_json={"sentence": "p"},
                         error="ValidationError: input_value='Karin Lindqvist-Testperson'")
        store.set_run_extras(run_id, {"document_ids": ["d1"]})
        store.add_event(run_id, "info", "one event")
        store._run("UPDATE runs SET created_at=? WHERE id=?", (stamp(age), run_id))
    store.set_outcome("ancient", "lead1", "won")

    assert store.sweep(payload_days=14, result_days=180, now=now) == {"payloads": 1, "runs": 1, "events": 1}
    assert store.get_payload("https://old.example/team") is None and store.get_payload("https://fresh.example/team")
    ancient = store.get_run("ancient")
    assert (ancient["result"], ancient["model"], ancient["strategy"]) == (None, None, None)
    # and the columns a person can hide in: the brief, the goal and plan built from it, an error that echoes a page
    assert (ancient["options"], ancient["goal"], ancient["plan"], ancient["extras"], ancient["error"]) == ({}, None, None, {}, None)
    assert "Karin" not in json.dumps(ancient)
    assert ancient["status"] == "done" and ancient["website"] == "https://nordlys.example" and ancient["created_at"] == stamp(181)
    assert ancient["outcomes"] == {"lead1": "won"} and store.events_after("ancient", 0) == []
    assert [r["id"] for r in store.list_runs()] == ["recent", "ancient", "stuck"]      # history stays honest
    assert store.get_run("recent")["result"] == {"leads": []} and store.events_after("recent", 0)
    assert store.get_run("recent")["options"]["brief"] and store.get_run("recent")["error"]
    assert store.get_run("stuck")["result"] == {"leads": []}                           # not terminal: not swept
    assert store.sweep(payload_days=14, result_days=180, now=now) == {"payloads": 0, "runs": 0, "events": 0}


def test_a_cached_register_answer_keeps_its_week_while_page_bodies_go_after_two_days(store):
    """Two things share the payload table and only one is about people. A fetched PAGE is reused for
    24 hours and can name anybody, so it goes at the configured age (2 days by default). A cached
    REGISTER answer is limited companies' own data, and a re-run inside a week is meant to cost no
    request (registers._CACHE_DAYS) — so it keeps that week."""
    now = datetime(2027, 6, 1, tzinfo=timezone.utc)
    stamp = lambda days: (now - timedelta(days=days)).isoformat(timespec="seconds")   # noqa: E731
    rows = (("https://hallsta-verkstad.example/team", "text/html", 3),
            ("https://dalarna-mekan.example/team", "text/html", 1),
            ("register:brreg:62.10:0", "application/json", 3),
            ("register:brreg:62.10:1", "application/json", 8))
    for url, kind, age in rows:
        store.put_payload(url, url, 200, kind, '{"hits": []}' if kind == "application/json" else "<p>Karin</p>")
        store._run("UPDATE payloads SET fetched_at=? WHERE url=?", (stamp(age), url))

    assert store.sweep(payload_days=2, result_days=180, now=now)["payloads"] == 2
    assert store.get_payload("https://hallsta-verkstad.example/team") is None, "a page that names people"
    assert store.get_payload("register:brreg:62.10:1") is None, "past the register's own week"
    assert store.get_payload("https://dalarna-mekan.example/team") and store.get_payload("register:brreg:62.10:0")
    # a longer setting governs both: the register answer never outlives the pages
    store._run("UPDATE payloads SET fetched_at=? WHERE url=?", (stamp(9), "register:brreg:62.10:0"))
    assert store.sweep(payload_days=10, result_days=180, now=now)["payloads"] == 0
    assert store.sweep(payload_days=8, result_days=180, now=now)["payloads"] == 1


def test_without_an_age_for_results_only_what_was_cached_goes_and_it_goes_in_steps(store, monkeypatch):
    """What a local server does by itself. A workspace first swept after months held 1.2 GB of pages, and deleting them in
    one statement held the file for seconds; nothing the owner made may go without being asked for."""
    now = datetime(2027, 6, 1, tzinfo=timezone.utc)
    old = (now - timedelta(days=900)).isoformat(timespec="seconds")
    store.create_run("r1", "https://nordlys.example", {"brief": "industry"})
    store.update_run("r1", status="done", result_json={"leads": [{"id": "l1"}]})
    store.add_event("r1", "info", "one event")
    store.add_source("r1", "hit", lane="news", url="https://news.example/b", title="Rubrik", snippet="Ingress")
    store.save_seller_model("k", {"seller_name": "Nordlys", "seller_site": "nordlys.example"}, status="draft")
    store.write("INSERT INTO company_memory(company_key,state,name,first_run_id,last_run_id,last_seen) "
                "VALUES('acme.example','delivered','Acme','r1','r1',?)", (old,))
    for n in range(7):
        store.put_payload(f"https://p{n}.example/", f"https://p{n}.example/", 200, "text/html", "<p>Karin</p>")
    for table, column in (("runs", "created_at"), ("sources", "ts"), ("seller_models", "created_at"),
                          ("payloads", "fetched_at")):
        store.write(f"UPDATE {table} SET {column}=?", (old,))

    steps, real = [], store._run                                          # noqa: SLF001
    monkeypatch.setattr(store_module, "_PAGES_CHUNK", 3)
    monkeypatch.setattr(store, "_run", lambda sql, args=(): steps.append(real(sql, args)) or steps[-1])
    assert store.sweep(payload_days=2, result_days=None, now=now) == {
        "payloads": 7, "runs": 0, "events": 0, "sources_blanked": 1}
    assert steps == [3, 3, 1]
    assert store.get_run("r1")["result"] == {"leads": [{"id": "l1"}]} and store.get_run("r1")["options"]
    assert store.events_after("r1", 0) and store.rows("SELECT 1 FROM seller_models") and store.rows(
        "SELECT 1 FROM company_memory")
    monkeypatch.undo()
    swept = store.sweep(payload_days=2, result_days=180, now=now)
    assert (swept["runs"], swept["versions"], swept["company_memory"]) == (1, 1, 1), "when the owner asks, it all goes"


def test_the_export_is_everything_that_is_the_workspaces_and_nothing_that_is_not(store):
    store.create_run("r1", "https://nordlys.example", {"n_leads": 4})
    store.update_run("r1", status="done", result_json={"leads": [{"company": {"domain": HALLSTA}, "person": None}]})
    store.add_event("r1", "info", "one event")
    store.set_outcome("r1", "lead1", "meeting")
    store.add_document(name="icp.md", kind="material", doc_type="md", size=9, sha256="e" * 64, text="Our ICP.")
    store.save_seller_model("key-a", {"seller_name": "Nordlys"})
    store.save_strategy("key-a", {"summary": "one play"}, status="approved")
    store.put_payload("https://someone-else.example/", "https://someone-else.example/", 200, "text/html", "<p>THEIR PAGE</p>")
    store.erase_person(KARIN, HALLSTA)

    out = store.export_all()
    # the store's own tables, and a feature's that says its rows are the owner's to download (tables.py)
    assert set(out) == {"exported_at", "runs", "documents", "seller_models", "strategies", "outcomes"} | {
        table.name for table in registered() if table.exported}
    assert out["runs"][0]["id"] == "r1" and out["runs"][0]["result"]["leads"] and out["runs"][0]["events"]
    assert out["documents"][0]["text"] == "Our ICP." and out["documents"][0]["name"] == "icp.md"
    assert out["seller_models"][0]["json"] == {"seller_name": "Nordlys"} and out["seller_models"][0]["content_key"] == "key-a"
    assert (out["strategies"][0]["version"], out["strategies"][0]["status"]) == (1, "approved")
    assert out["outcomes"] == [{"run_id": "r1", "lead_id": "lead1", "mark": "meeting", "ts": out["outcomes"][0]["ts"]}]
    blob = json.dumps(out)
    assert "THEIR PAGE" not in blob and store.person_hash(KARIN, HALLSTA) not in blob and store._pepper not in blob


def test_the_download_is_written_a_run_at_a_time_and_reads_back_as_the_whole(store, monkeypatch):
    """Read and rendered as one value, a workspace of a thousand runs took several times its size in memory."""
    for i in range(5):
        store.create_run(f"r{i}", "https://nordlys.example", {"brief": "x" * 80_000})
        store.add_event(f"r{i}", "info", "one event")
    store.write("UPDATE events SET data_json=? WHERE run_id='r1'", ('{"said": "half a pair \\ud83d"}',))    # no encoder writes it
    store.save_strategy("key-a", {"summary": "one play"}, status="approved")
    whole = store.export_all()
    read: list[str] = []
    real = Store.get_run
    monkeypatch.setattr(Store, "get_run", lambda self, run_id: read.append(run_id) or real(self, run_id))

    pieces = json_pieces(store.export_parts())
    first = next(pieces)
    assert read == ["r0"], "the rest of the workspace waits until this piece is out"
    sent = [first, *pieces]
    out = json.loads(b"".join(sent))
    assert {**out, "exported_at": ""} == {**whole, "exported_at": ""} and list(out) == list(whole)
    # a client has a minute for each piece (``middleware.SEND_IDLE_S``): one long run is not one of them
    assert max(map(len, sent)) <= 64 * 1024 and all(sent)


def test_a_backup_is_a_whole_database_even_while_the_original_is_in_wal_mode(store, tmp_path):
    store.create_run("r1", "https://nordlys.example", {})
    store.add_document(name="icp.md", kind="material", doc_type="md", size=9, sha256="e" * 64, text="Our ICP.")
    dest = store.backup(tmp_path / "backups" / "ws.sqlite3")
    assert {"runs", "events", "documents", "strategies", "seller_models", "erasure_index"} <= tables(dest)
    copy_ = Store(dest)
    assert copy_.get_run("r1")["status"] == "queued" and copy_.list_documents()[0]["name"] == "icp.md"
    copy_.close()


def test_a_backup_is_readable_by_its_owner_only(store, tmp_path, monkeypatch):
    """The copy holds every prospect's name and lands outside the 0700 workspace directory."""
    real, modes_when_sqlite_opened_it = sqlite3.connect, []

    def watching(path, *args, **kwargs):
        modes_when_sqlite_opened_it.append(stat.S_IMODE(Path(path).stat().st_mode) if Path(path).exists() else None)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", watching)
    before = os.umask(0o022)                              # the default that made it 0644 in a 0755 directory
    try:
        dest = store.backup(tmp_path / "backups" / "ws-a.sqlite3")
        assert modes_when_sqlite_opened_it == [0o600]     # owner-only BEFORE the first page is copied into it
        stale = tmp_path / "backups" / "older.sqlite3"
        stale.write_bytes(b"")
        stale.chmod(0o644)                                # a file that was already there is tightened too
        store.backup(stale)
    finally:
        os.umask(before)
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600 and stat.S_IMODE(stale.stat().st_mode) == 0o600
    assert stat.S_IMODE(dest.parent.stat().st_mode) == 0o700


def test_a_backup_that_fails_the_integrity_check_is_an_error_not_a_backup(store, tmp_path, monkeypatch):
    real = sqlite3.connect

    class Corrupt(sqlite3.Connection):
        def execute(self, sql, *args):                     # type: ignore[override]
            if "integrity_check" in sql:
                return super().execute("SELECT 'row 3 missing from index documents_sha256'")
            return super().execute(sql, *args)

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: real(*a, factory=Corrupt, **kw))
    with pytest.raises(RuntimeError, match="integrity check"):
        store.backup(tmp_path / "bad.sqlite3")


def test_close_folds_the_wal_into_the_main_file_and_may_be_called_twice(settings):
    store = Store(settings.db_path)
    store.create_run("r1", "https://nordlys.example", {})
    wal = settings.db_path.with_name(settings.db_path.name + "-wal")
    assert wal.is_file() and wal.stat().st_size > 0
    store.close()
    store.close()
    assert not wal.exists() or wal.stat().st_size == 0
    assert "r1" in settings.db_path.read_bytes().decode("latin-1")         # a plain file copy is now whole


# ── erasure ──────────────────────────────────────────────────────────────────


def test_erasing_purges_cached_pages_tells_the_control_plane_and_says_so_in_the_ledger(settings):
    reported: list[str] = []
    store = Store(settings.db_path, on_erase=reported.append)
    run = golden(settings, store, n_leads=4)
    cached = {r["url"]: r["body"] for r in store._all("SELECT url,body FROM payloads")}
    assert any(HALLSTA in u for u in cached)
    # the control for the press-page assertion below: a page on ANOTHER domain prints her name
    assert "Karin Lindqvist" in cached["https://branschnytt.example/hallsta-hallbarhet"]
    assert KARIN in people_in(run["result"])
    assert any(KARIN in line for line in lead_for(run["result"], HALLSTA)["why"])     # deliver.explain names her

    assert store.erase_person(KARIN, f"https://www.{HALLSTA}/om-oss") == 1            # a pasted URL reaches the same hash
    assert reported == [store.person_hash(KARIN, HALLSTA)]
    left = store._all("SELECT url,body FROM payloads")
    assert left and not any(HALLSTA in r["url"] for r in left)                  # the company's own pages are gone
    assert not any("karin lindqvist" in " ".join(r["body"].casefold().split()) for r in left)   # and the press page naming her
    assert any("ostgota-gjuteri.example" in r["url"] for r in left)             # nobody else's are touched

    after = store.get_run(run["id"])
    lead = lead_for(after["result"], HALLSTA)
    assert lead["person"] is None and lead["status"] == "company_only" and "person_erased_on_request" in lead["gaps"]
    assert "Karin" not in json.dumps(after["result"], ensure_ascii=False)
    applied = [e for e in store.events_after(run["id"], 0) if e["kind"] == "erasure_applied"]
    assert len(applied) == 1 and applied[0]["data"]["people_removed"] == 1 and applied[0]["data"]["payloads_purged"] >= 1
    assert "Karin" not in json.dumps(applied, ensure_ascii=False) and "Lindqvist" not in json.dumps(applied, ensure_ascii=False)
    store.close()


def test_a_snapshot_written_after_an_erasure_cannot_bring_the_person_back(settings, store):
    run = golden(settings, store, n_leads=4)
    in_memory = copy.deepcopy(run["result"])              # what a still-running engine holds
    untouched = copy.deepcopy(in_memory)
    store.erase_person(KARIN, HALLSTA)

    store.update_run(run["id"], result_json=in_memory)    # the engine's next snapshot
    stored = store.get_run(run["id"])["result"]
    assert KARIN not in people_in(stored) and "Karin" not in json.dumps(stored, ensure_ascii=False)
    assert lead_for(stored, HALLSTA)["status"] == "company_only"
    assert in_memory == untouched                         # copy-on-write: the caller's object is not rewritten
    assert people_in(stored) == people_in(untouched) - {KARIN}                  # and nobody else is lost

    store.update_run(run["id"], result_json=json.dumps(untouched))              # a pre-serialised snapshot too
    assert KARIN not in people_in(store.get_run(run["id"])["result"])


def test_a_lead_whose_person_is_erased_is_routed_scored_ranked_and_counted_as_the_company_only_lead_it_is(settings, store):
    """Erasing the person used to leave the lead "personal priority — a named senior person", its
    person dial at 0.9, first in the ranking, and the gap report counting her as found."""
    from phiuto.deliver import COMPANY_ONLY_REASON, NOBODY_IDENTIFIABLE, SWITCHBOARD_STEP
    run = golden(settings, store, n_leads=5)
    before = run["result"]
    karin = lead_for(before, HALLSTA)
    # the control: a named senior person, first, routed for a personal touch — "priority": its expansion news prints
    # its date (the fixture web writes ``@-20d`` as a date, gateway.fixture_transport), so the date is kept (Q1 item 1)
    assert karin["rank"] == 1 and karin["routing"]["route"] == "personal_priority"
    assert karin["confidence"]["person_identification"] > 0.8
    named_before = sum(1 for lead in before["leads"] if lead["person"])
    assert next(s["count"] for s in before["gap_report"]["funnel"] if s["label"] == "Person identified") == named_before

    assert store.erase_person(KARIN, HALLSTA) == 1
    after = store.get_run(run["id"])["result"]
    lead = lead_for(after, HALLSTA)
    fit = lead["confidence"]["company_fit"]
    assert lead["status"] == "company_only" and lead["routing"] == {
        "route": "hold_for_signal" if fit >= 0.7 else "skip", "automation_allowed": False, "reason": COMPANY_ONLY_REASON}
    assert (lead["confidence"]["person_identification"], lead["confidence"]["headline"],
            lead["confidence"]["limited_by"]) == (0.0, round(fit * 0.6, 2), NOBODY_IDENTIFIABLE)
    assert not any(line.startswith(("Person named", "Role ", "No role in the target function"))
                   for line in lead["confidence"]["basis"])
    assert lead["raise_confidence"][0] == SWITCHBOARD_STEP and "company-only lead" in " ".join(lead["why_not"])
    assert "Strong fit" not in json.dumps(lead, ensure_ascii=False) and "senior" not in lead["routing"]["reason"]
    # ranked again: behind every lead that still has a person, and the ranks still run 1…n
    ranks = {l["company"]["domain"]: l["rank"] for l in after["leads"]}
    assert sorted(ranks.values()) == list(range(1, len(after["leads"]) + 1))
    assert all(ranks[HALLSTA] > l["rank"] for l in after["leads"] if l["person"])
    assert [l["rank"] for l in after["leads"]] == sorted(l["rank"] for l in after["leads"])
    # …and counted again
    report = after["gap_report"]
    named = sum(1 for l in after["leads"] if l["person"])
    assert named == named_before - 1
    assert (report["qualifying"], report["company_only"]) == (before["gap_report"]["qualifying"] - 1,
                                                              before["gap_report"]["company_only"] + 1)
    assert next(s["count"] for s in report["funnel"] if s["label"] == "Person identified") == named
    assert report["narrative"].startswith(f"Found {named} of 5 leads with a named person")
    assert report["termination"] == before["gap_report"]["termination"] and report["requested"] == 5
    # a snapshot the still-running engine writes afterwards is rewritten the same way on the way in
    store.update_run(run["id"], result_json=before)
    assert store.get_run(run["id"])["result"] == after


def test_the_erasure_finds_the_name_however_a_cached_page_spells_it(store):
    """Privacy notice B.6 step 5: "any other cached page that prints your full name". A page prints a
    name through entities, a no-break space or an inline tag as often as in plain text."""
    spelled = {"https://press.example/1": "<p>Gunnar P&aring;hittsson leder arbetet.</p>",
               "https://press.example/2": "<p>Gunnar P&#229;hittsson, VD</p>",
               "https://press.example/3": "<p>Gunnar&nbsp;Påhittsson</p>",
               "https://press.example/4": "<p><strong>Gunnar</strong> Påhittsson berättar</p>",
               "https://press.example/5": "<p>GUNNAR PÅHITTSSON</p>"}
    others = {"https://press.example/6": "<p>Gunnar Andersson och Per Påhittsson</p>",
              "https://press.example/7": "<p>Gunnarsson Påhitt AB</p>"}
    for url, body in {**spelled, **others}.items():
        store.put_payload(url, url, 200, "text/html", body)
    report = store.erase_person_report("Gunnar Påhittsson", "dalarna-mekan.example")
    assert report["payloads_purged"] == len(spelled)
    assert {r["url"] for r in store._all("SELECT url FROM payloads")} == set(others)       # nobody else's page goes


def test_page_layouts_an_earlier_version_remembered_go_when_the_workspace_opens(store):
    """Nothing reads that file any more, no erasure looks in it, and a page's address in it can spell a name."""
    left = [store.path.parent / f"adaptive.sqlite3{tail}" for tail in ("", "-wal", "-shm")]
    for path in left:
        path.write_bytes(b"hallsta-verkstad.example:/team/karin-lindqvist:people")
    Store(store.path, pepper="p").close()
    assert not any(path.exists() for path in left) and store.path.is_file()


def test_a_buying_group_member_is_erased_like_an_owner(settings, store):
    run = golden(settings, store, n_leads=4)
    assert "Maja Exempelsson" in people_in(run["result"])
    assert store.erase_person("maja  EXEMPELSSON", HALLSTA) == 1
    lead = lead_for(store.get_run(run["id"])["result"], HALLSTA)
    assert lead["person"]["name"] == KARIN and lead["status"] == "qualifying"      # the owner is untouched
    assert [p["name"] for p in lead["buying_group"]] == ["Olle Provsson"]


def test_a_person_erased_through_another_workspace_is_never_collected_here(settings):
    erased_elsewhere: set[str] = set()
    store = Store(settings.db_path, pepper="one-pepper-for-every-workspace", is_globally_erased=erased_elsewhere.__contains__)
    assert not store.is_erased(KARIN, HALLSTA)
    erased_elsewhere.add(store.person_hash(KARIN, HALLSTA))
    assert store.is_erased(KARIN, HALLSTA) and not store.is_erased("Sven Fiktivsson", "ostgota-gjuteri.example")
    run = golden(settings, store, n_leads=4)
    assert "Karin" not in json.dumps(run["result"], ensure_ascii=False)
    assert "Sven Fiktivsson" in people_in(run["result"])
    store.close()


def test_a_supplied_pepper_is_used_not_stored_and_an_older_stored_one_is_still_honoured(tmp_path):
    old = Store(tmp_path / "a" / "phiuto.sqlite3")                     # local mode: a random pepper in meta
    old.erase_person(KARIN, HALLSTA)
    old.close()
    moved = Store(tmp_path / "a" / "phiuto.sqlite3", pepper="derived-from-the-secret")
    assert moved.is_erased(KARIN, HALLSTA)                             # a change of mode forgets nobody
    moved.close()

    one = Store(tmp_path / "b" / "phiuto.sqlite3", pepper="derived-from-the-secret")
    two = Store(tmp_path / "c" / "phiuto.sqlite3", pepper="derived-from-the-secret")
    assert one.person_hash(KARIN, HALLSTA) == two.person_hash(KARIN, HALLSTA)      # comparable across workspaces
    assert one._one("SELECT COUNT(*) AS n FROM meta")["n"] == 0
    for file in (tmp_path / "b").iterdir():
        assert b"derived-from-the-secret" not in file.read_bytes()
    one.close()
    two.close()


def test_a_rotated_secret_forgets_nobody_when_the_previous_pepper_is_supplied(tmp_path):
    """Only hashes are kept, so an erasure indexed under the old pepper cannot be re-hashed — it can only be asked about."""
    path = tmp_path / "phiuto.sqlite3"
    erased_everywhere: set[str] = set()
    first = Store(path, pepper="pepper-of-secret-1", on_erase=erased_everywhere.add)
    first.erase_person(KARIN, HALLSTA)
    old_hash = first.person_hash(KARIN, HALLSTA)
    first.close()

    forgetful = Store(path, pepper="pepper-of-secret-2")                         # the control: a bare rotation DOES forget
    assert not forgetful.is_erased(KARIN, HALLSTA)
    forgetful.close()

    rotated = Store(path, pepper="pepper-of-secret-2", previous_peppers=["pepper-of-secret-1"])
    assert rotated.is_erased(KARIN, HALLSTA) and not rotated.is_erased("Sven Fiktivsson", HALLSTA)
    assert rotated.person_hash(KARIN, HALLSTA) != old_hash                       # new erasures use the current pepper
    rotated.create_run("r1", "https://nordlys.example", {})
    rotated.update_run("r1", result_json={"leads": [{"company": {"domain": HALLSTA}, "person": {"name": KARIN}}]})
    assert rotated.get_run("r1")["result"]["leads"][0]["person"] is None         # the snapshot check honours it too
    rotated.close()

    # the GLOBAL index holds her under the old pepper as well: another workspace, after the rotation, still asks
    elsewhere = Store(tmp_path / "other" / "phiuto.sqlite3", pepper="pepper-of-secret-2",
                      previous_peppers=["pepper-of-secret-1"], is_globally_erased=erased_everywhere.__contains__)
    assert erased_everywhere == {old_hash} and elsewhere.is_erased(KARIN, HALLSTA)
    elsewhere.close()


def test_when_the_control_plane_cannot_be_asked_nobody_is_collected(settings):
    """Fail closed: not knowing whether a person was erased elsewhere is treated as "do not store her"."""
    def down(_hash: str) -> bool:
        raise sqlite3.OperationalError("database is locked")

    store = Store(settings.db_path, pepper="one-pepper-for-every-workspace", is_globally_erased=down)
    with pytest.raises(sqlite3.OperationalError):
        store.is_erased(KARIN, HALLSTA)
    store.create_run("r1", "https://nordlys.example", {})
    with pytest.raises(sqlite3.OperationalError):
        store.update_run("r1", result_json={"leads": [{"company": {"domain": HALLSTA}, "person": {"name": KARIN}}]})
    assert store.get_run("r1")["result"] is None                                 # the snapshot was not written
    store.close()


def test_the_same_name_in_another_unicode_form_is_the_same_person(store):
    assert ASA != ASA_NFD and store.person_hash(ASA, HALLSTA) == store.person_hash(ASA_NFD, HALLSTA)
    store.create_run("r1", "https://nordlys.example", {})
    store.put_payload("https://branschnytt.example/a", "https://branschnytt.example/a", 200, "text/html",
                      f"<p>Ny vd: {ASA_NFD}.</p>")                               # decomposed on the page
    store.put_payload("https://branschnytt.example/b", "https://branschnytt.example/b", 200, "text/html",
                      f"<h1>{ASA.upper()}</h1>")                                 # capitals SQL's lower() cannot fold
    store.put_payload("https://branschnytt.example/c", "https://branschnytt.example/c", 200, "text/html",
                      "<p>Åsa Berg-Testperson och Örjan Öberg</p>")              # shares every part, is not her
    assert store.erase_person_report(ASA, HALLSTA)["payloads_purged"] == 2
    assert [r["url"] for r in store._all("SELECT url FROM payloads")] == ["https://branschnytt.example/c"]
    assert store.is_erased(ASA_NFD, HALLSTA) and store.is_erased(f" {ASA.upper()}{NBSP}", f"https://www.{HALLSTA}/")

    snapshot = {"leads": [{"company": {"domain": HALLSTA}, "person": {"name": ASA_NFD}, "buying_group": [],
                           "why": [f"{ASA_NFD} äger frågan."], "gaps": []}]}
    store.update_run("r1", result_json=snapshot)                                 # a live run found her in the other form
    lead = store.get_run("r1")["result"]["leads"][0]
    assert lead["person"] is None and lead["why"] == [] and lead["status"] == "company_only"

    # an entry indexed BEFORE names were folded across Unicode forms still holds for the form it was filed in
    filed = unicodedata.normalize("NFD", "Örjan Åkesson-Testperson")
    old_style = hashlib.sha256(f"{store._pepper}|{' '.join(filed.casefold().split())}|{HALLSTA}".encode()).hexdigest()
    assert not store.is_erased(filed, HALLSTA)
    store._run("INSERT INTO erasure_index(hash,created_at) VALUES(?,?)", (old_style, "2026-01-01T00:00:00+00:00"))
    assert store.is_erased(filed, HALLSTA)


def test_a_name_sqlite_cannot_search_for_is_still_found(store):
    """No ASCII stretch to pre-filter on: every row is read instead — slower, never less thorough."""
    name = "李 伟"
    assert store_module._needles(named.fold(name)) == []
    assert store_module._needles("karin strauss-öberg") == ["karin", "strau", "berg"]     # never across an "ss" or an "ö"
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", result_json={"leads": [{"company": {"domain": HALLSTA}, "person": {"name": name}}]})
    store.put_payload("https://branschnytt.example/a", "https://branschnytt.example/a", 200, "text/html", f"<p>{name}</p>")
    assert store.erase_person_report(name, HALLSTA) == {"runs_rewritten": 1, "people_removed": 1, "payloads_purged": 1}
    assert store.get_run("r1")["result"]["leads"][0]["person"] is None


def test_a_stored_result_that_cannot_hold_the_name_is_never_parsed(store, monkeypatch):
    """One tenant's erase must not read every other result into memory: SQLite rules rows out first."""
    parsed: list[int] = []
    real = store_module._tombstone
    monkeypatch.setattr(store_module, "_tombstone", lambda *a, **kw: parsed.append(1) or real(*a, **kw))
    for run_id in ("r1", "r2", "r3"):
        store.create_run(run_id, "https://nordlys.example", {})
        store.update_run(run_id, result_json={"leads": [{"company": {"domain": HALLSTA}, "person": None,
                                                         "why": ["Nobody publicly identifiable."]}]})
    store.update_run("r3", result_json={"leads": [{"company": {"domain": HALLSTA}, "person": {"name": "IDENTIFIABLE  Nils-Fiktivman"}}]})
    parsed.clear()
    # the longest word of this invented name is in every result; a row is only read when ALL of its words are
    assert store.erase_person("Identifiable Nils-Fiktivman", HALLSTA) == 1 and len(parsed) == 1
    assert store.get_run("r3")["result"]["leads"][0]["person"] is None


def test_an_erasure_reaches_the_free_text_about_the_company_and_the_error_column(store):
    """A signal that quotes "new CEO Karin …" names her with no person record in sight."""
    quote = "Hallsta Verkstad har utsett Karin  Lindqvist-Testpersons efterträdare."      # two spaces, a genitive
    lead = {"company": {"domain": f"www.{HALLSTA}", "name": "Hallsta Verkstad"}, "person": None, "buying_group": [],
            "signals": [{"type": "leadership_change", "summary": f"Ny vd efter {KARIN}",
                         "evidence": [{"url": "https://branschnytt.example/x", "quote": quote}]}],
            "why": ["Bolaget växer."], "gaps": []}
    namesake = {"company": {"domain": "ostgota-gjuteri.example"}, "person": {"name": KARIN}, "buying_group": []}
    rejected = [{"company_name": "Hallsta Verkstad", "domain": HALLSTA, "reason": f"{KARIN} avböjde", "evidence": []},
                {"company_name": "Annan", "domain": "annan.example", "reason": f"{KARIN} nämns", "evidence": []}]
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", status="failed", result_json={"leads": [lead, namesake], "rejected": rejected},
                     error=f"ValidationError: input_value='{KARIN}'")
    store.create_run("r2", "https://nordlys.example", {})
    store.update_run("r2", result_json={"leads": [namesake]})                   # the same name at another company

    report = store.erase_person_report(KARIN, HALLSTA)
    assert report == {"runs_rewritten": 1, "people_removed": 0, "payloads_purged": 0}
    run = store.get_run("r1")
    got = run["result"]["leads"][0]
    assert got["signals"][0]["summary"] == "Ny vd efter [erased on request]"
    assert got["signals"][0]["evidence"][0]["quote"] == "Hallsta Verkstad har utsett [erased on request]s efterträdare."
    assert got["why"] == ["Bolaget växer."] and run["error"] == "ValidationError: input_value='[erased on request]'"
    assert run["result"]["rejected"][0]["reason"] == "[erased on request] avböjde"
    # scoped to the company: a namesake elsewhere is another person, and she stays
    assert run["result"]["leads"][1] == namesake and run["result"]["rejected"][1] == rejected[1]
    assert store.get_run("r2")["result"] == {"leads": [namesake]} and store.events_after("r2", 0) == []


def test_an_erasure_that_matches_nothing_still_leaves_a_trace_and_says_what_it_did(settings):
    reported: list[str] = []
    store = Store(settings.db_path, on_erase=reported.append)
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", result_json={"leads": []})
    store.put_payload(f"https://{HALLSTA}/team", f"https://{HALLSTA}/team", 200, "text/html", "<p>team</p>")
    assert store.erase_person_report(KARIN, HALLSTA) == {"runs_rewritten": 0, "people_removed": 0, "payloads_purged": 1}
    assert store.erase_person("Nobody Atall-Testperson", "nowhere.example") == 0          # a precautionary request
    assert len(reported) == 2 and store.is_erased("Nobody Atall-Testperson", "nowhere.example")
    trace = store.events_after(WORKSPACE_LEDGER, 0)
    assert [e["kind"] for e in trace] == ["erasure_applied"] * 2 and store.events_after("r1", 0) == []
    # the workspace's own trace also counts the model and playbook versions it rewrote (spec §5.6)
    assert trace[0]["data"] == {"runs_rewritten": 0, "people_removed": 0, "payloads_purged": 1, "versions_rewritten": 0}
    assert "Karin" not in json.dumps(trace) and "Nobody" not in json.dumps(trace) and HALLSTA not in json.dumps(trace)
    assert [r["id"] for r in store.list_runs()] == ["r1"] and store.active_run_ids() == ["r1"]   # the ledger is not a run
    store.close()


def test_erased_and_swept_values_are_gone_from_the_files_not_only_from_the_rows(settings, tmp_path):
    """SQLite leaves deleted values in free pages unless told otherwise, and an online backup copies free pages."""
    def residue() -> dict[str, int]:
        found = {}
        for file in tmp_path.rglob("*"):
            if file.is_file():
                raw = file.read_bytes()
                hits = raw.count(b"Karin Lindqvist") + raw.lower().count(b"karin.lindqvist") + raw.count(b"SWEPT-BODY")
                if hits:
                    found[file.name] = hits
        return found

    store = Store(settings.db_path)
    assert store._one("PRAGMA secure_delete")[0] == 1                          # per connection, whatever the build's default
    run = golden(settings, store, n_leads=4)
    store.put_payload("https://old.example/", "https://old.example/", 200, "text/html", "<p>SWEPT-BODY</p>" * 2000)
    assert residue()                                                           # the control: she IS in the files now
    assert store.erase_person(KARIN, HALLSTA) == 1
    assert store.sweep(payload_days=0, result_days=9999, now=datetime.now(timezone.utc) + timedelta(days=1))["payloads"] > 0
    assert "Karin" not in json.dumps(store.get_run(run["id"]), ensure_ascii=False)
    store.backup(tmp_path / "backups" / "copy.sqlite3")
    assert residue() == {}                                                     # main file, -wal and the backup, still open
    store.close()
    assert residue() == {}


def test_an_erasure_on_a_second_connection_cannot_overwrite_a_newer_snapshot(settings, monkeypatch):
    """`admin erase` runs beside the server: its read-modify-write must not land a stale copy over a run's final result."""
    person = {"name": KARIN}
    partial = {"leads": [{"company": {"domain": HALLSTA}, "person": person, "buying_group": []}], "gap_report": None}
    final = {"leads": [*partial["leads"], {"company": {"domain": "ostgota-gjuteri.example"}, "person": None}],
             "gap_report": {"requested": 2}}
    server, operator = Store(settings.db_path), Store(settings.db_path)
    server.create_run("r1", "https://nordlys.example", {})
    server.update_run("r1", status="running", result_json=partial)

    real, engine_writes, writer_errors = store_module._tombstone, [], []

    def final_snapshot() -> None:
        try:
            server.update_run("r1", status="done", result_json=final)
        except BaseException as exc:                      # a writer that dies is the finding — never a stray warning
            writer_errors.append(exc)

    def while_the_operator_holds_the_row(*args, **kwargs):
        if not engine_writes:                             # the engine finishes at the worst possible moment
            writer = threading.Thread(target=final_snapshot)
            engine_writes.append(writer)                  # first: the writer's own snapshot check lands here too
            writer.start()
            writer.join(timeout=0.3)
            assert writer.is_alive()                      # it WAITS for the operator's transaction; it does not slip in
        return real(*args, **kwargs)

    monkeypatch.setattr(store_module, "_tombstone", while_the_operator_holds_the_row)
    try:
        assert operator.erase_person(KARIN, HALLSTA) == 1
        engine_writes[0].join(timeout=10)
        assert not engine_writes[0].is_alive() and writer_errors == []
        run = server.get_run("r1")
        assert run["status"] == "done" and len(run["result"]["leads"]) == 2
        assert run["result"]["gap_report"] == {"requested": 2}
        assert run["result"]["leads"][0]["person"] is None    # the final delivery is kept, and she is not in it
    finally:
        # Whatever failed above, the writer is waited for BEFORE its connection goes: a thread that
        # outlives the test runs update_run() against a closed database, and pytest reports that as
        # an unhandled thread exception on whichever test happens to be running by then.
        for writer in engine_writes:
            writer.join(timeout=10)
        server.close()
        operator.close()


def test_two_connections_never_pick_the_same_ledger_sequence(settings):
    one, two = Store(settings.db_path), Store(settings.db_path)
    one.create_run("r1", "https://nordlys.example", {})
    failures: list[BaseException] = []

    def write(store: Store) -> None:
        try:
            for i in range(80):
                store.add_event("r1", "info", f"event {i}")
        except BaseException as exc:                      # an IntegrityError here is a client's live run dying
            failures.append(exc)

    threads = [threading.Thread(target=write, args=(s,)) for s in (one, two)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert failures == [] and [e["seq"] for e in one.events_after("r1", 0)] == list(range(1, 161))
    one.close()
    two.close()


# ── numbers that are not numbers ─────────────────────────────────────────────


def test_a_stored_row_is_always_valid_json(store):
    """json.dumps writes NaN as a bare token no parser accepts: one such number broke GET /api/runs/{id} AND the export."""
    store.create_run("r1", "https://nordlys.example", {"budget_eur": NAN, "max_minutes": INF, "n_leads": 4})
    store.update_run("r1", result_json={"leads": [{"confidence": {"headline": NAN, "timing": 0.5}}], "cost": [-INF, 1.5]})
    store.add_event("r1", "info", "cost so far", {"eur": NAN})
    store.set_run_extras("r1", {"ratio": INF})
    store.save_strategy("key-a", {"cost_eur": NAN})
    stored = "".join(str(v) for row in store._all("SELECT * FROM runs") for v in tuple(row)) + \
        "".join(r["data_json"] for r in store._all("SELECT data_json FROM events")) + \
        "".join(r["json"] for r in store._all("SELECT json FROM strategies"))
    assert "NaN" not in stored and "Infinity" not in stored and stored.count("null") >= 6      # what is ON DISK is JSON
    run = store.get_run("r1")
    assert run["options"] == {"budget_eur": None, "max_minutes": None, "n_leads": 4} and run["extras"] == {"ratio": None}
    assert run["result"] == {"leads": [{"confidence": {"headline": None, "timing": 0.5}}], "cost": [None, 1.5]}
    # a row an earlier version wrote with the token in it reads as null instead of poisoning the response
    store._run("UPDATE runs SET goal_json=? WHERE id='r1'", ('{"capacity": NaN, "ceiling": -Infinity}',))
    assert store.get_run("r1")["goal"] == {"capacity": None, "ceiling": None}
    json.dumps([store.get_run("r1"), store.events_after("r1", 0), store.export_all()], allow_nan=False)   # raises on a NaN


def test_the_ledger_keeps_ordinary_words_that_merely_look_like_the_start_of_a_key(store):
    """Event data and extras are scrubbed recursively; a company called desk-solutions must come out whole."""
    store.create_run("r1", "https://nordlys.example", {})
    data = {"domain": "task-management.example", "reason": "risk-assessment failed", "slug": "sk-byggentreprenad-i-norrland"}
    store.add_event("r1", "info", "risk-assessment failed for desk-solutions.example", data)
    store.set_run_extras("r1", {"documents": ["risk-assessment-2026.pdf"], "website": "https://desk-solutions.example"})
    event = store.events_after("r1", 0)[0]
    assert event["data"] == data and event["message"] == "risk-assessment failed for desk-solutions.example"
    assert store.get_run("r1")["extras"] == {"documents": ["risk-assessment-2026.pdf"], "website": "https://desk-solutions.example"}


# ── one connection, many threads: no cursor may leave the lock ───────────────
# The engine writes on the event loop while an erasure and every ``asyncio.to_thread`` caller use the
# SAME connection from worker threads. A helper that hands back a live cursor lets its caller step
# the statement after the lock is gone — beside whatever another thread is executing by then.

_FETCHES = {"fetchone", "fetchall", "fetchmany", "rowcount", "lastrowid"}
_STATEMENTS = {"execute", "executemany", "executescript"}


def _is_self_db(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "_db"
            and isinstance(node.value, ast.Name) and node.value.id == "self")


def _takes_the_lock(item: ast.withitem) -> bool:
    held = item.context_expr
    if isinstance(held, ast.Call):
        held = held.func
    return (isinstance(held, ast.Attribute) and held.attr in {"_lock", "_tx"}
            and isinstance(held.value, ast.Name) and held.value.id == "self")


def _outside_the_lock(method: ast.FunctionDef) -> list[str]:
    """Every use of the shared connection in one method that is not lexically inside
    ``with self._lock`` / ``with self._tx()``, and every cursor the method hands to its caller."""
    found: list[str] = []

    def walk(node: ast.AST, locked: bool) -> None:
        if isinstance(node, ast.With) and any(_takes_the_lock(item) for item in node.items):
            locked = True
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Attribute) and node.value.func.attr in _STATEMENTS:
            found.append(f"{method.name}:{node.lineno} returns a live cursor")
        if isinstance(node, ast.Attribute) and not locked:
            on_shared = _is_self_db(node.value) or (isinstance(node.value, ast.Name) and node.value.id == "db")
            if node.attr in _FETCHES or (node.attr in _STATEMENTS | {"backup", "in_transaction"} and on_shared):
                found.append(f"{method.name}:{node.lineno} uses .{node.attr} outside the lock")
        for child in ast.iter_child_nodes(node):
            walk(child, locked)

    walk(method, False)
    return found


def _store_methods() -> list[ast.FunctionDef]:
    tree = ast.parse(inspect.getsource(store_module))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Store")
    return [n for n in cls.body if isinstance(n, ast.FunctionDef)]


def test_no_method_of_the_store_touches_the_connection_outside_the_lock():
    """By inspection, so a method added tomorrow is covered the day it is written."""
    # __init__ builds the connection before any other thread can know the object exists
    problems = [p for method in _store_methods() if method.name != "__init__" for p in _outside_the_lock(method)]
    assert problems == []
    assert len(_store_methods()) > 40                     # the walk really found the class it is about


def test_the_inspection_catches_the_defect_it_is_there_for():
    """The control: the helper as it was (a cursor returned from inside the lock, fetched by the
    caller after it) and a bare fetch must both be reported, or the test above proves nothing."""
    old = ast.parse(
        "class Store:\n"
        "    def _exec(self, sql, args=()):\n"
        "        with self._lock:\n"
        "            return self._db.execute(sql, args)\n"
        "    def get_payload(self, url):\n"
        "        return self._exec('SELECT 1').fetchone()\n"
        "    def count(self):\n"
        "        return self._db.execute('SELECT 1')\n").body[0]
    found = [p for method in old.body for p in _outside_the_lock(method)]
    assert [p.split(":")[0] for p in found] == ["_exec", "get_payload", "count", "count"]


class _TrackedLock:
    """An RLock that can say whether the calling thread holds it."""

    def __init__(self) -> None:
        self._inner, self._owner, self._depth = threading.RLock(), None, 0

    def __enter__(self) -> "_TrackedLock":
        self._inner.acquire()
        self._owner, self._depth = threading.get_ident(), self._depth + 1
        return self

    def __exit__(self, *exc: object) -> None:
        self._depth -= 1
        if self._depth == 0:
            self._owner = None
        self._inner.release()

    def held(self) -> bool:
        return self._owner == threading.get_ident()


class _GuardedCursor:
    def __init__(self, cursor: sqlite3.Cursor, lock: _TrackedLock) -> None:
        self._cursor, self._lock = cursor, lock

    def fetchone(self):
        assert self._lock.held(), "fetchone() ran after the lock was released"
        return self._cursor.fetchone()

    def fetchall(self):
        assert self._lock.held(), "fetchall() ran after the lock was released"
        return self._cursor.fetchall()

    def __iter__(self):
        assert self._lock.held(), "a cursor was iterated after the lock was released"
        return iter(self._cursor.fetchall())

    @property
    def rowcount(self) -> int:
        assert self._lock.held(), "rowcount was read after the lock was released"
        return self._cursor.rowcount


class _GuardedConnection:
    """Stands in for ``Store._db`` and refuses any use of the connection outside the lock."""

    def __init__(self, db: sqlite3.Connection, lock: _TrackedLock) -> None:
        self._db, self._lock = db, lock

    def execute(self, sql: str, args: tuple = ()) -> _GuardedCursor:
        assert self._lock.held(), f"a statement ran outside the lock: {sql[:50]}"
        return _GuardedCursor(self._db.execute(sql, args), self._lock)

    def executemany(self, sql: str, rows) -> _GuardedCursor:
        assert self._lock.held(), f"a statement ran outside the lock: {sql[:50]}"
        return _GuardedCursor(self._db.executemany(sql, rows), self._lock)

    def backup(self, target: sqlite3.Connection) -> None:
        assert self._lock.held(), "the backup ran outside the lock"
        self._db.backup(target)

    @property
    def in_transaction(self) -> bool:
        assert self._lock.held(), "in_transaction was read outside the lock"
        return self._db.in_transaction

    def close(self) -> None:
        assert self._lock.held(), "the connection was closed outside the lock"
        self._db.close()


def test_no_statement_and_no_fetch_ever_happens_outside_the_lock(settings, tmp_path):
    """At run time, across the WHOLE public surface — the list of methods is read from the class, so
    one that is added and not exercised here fails this test instead of escaping it."""
    store = Store(settings.db_path)
    lock = _TrackedLock()
    store._lock, store._db = lock, _GuardedConnection(store._db, lock)
    public = {name for name, member in vars(Store).items() if inspect.isfunction(member) and not name.startswith("_")}
    called: set[str] = set()

    def recorded(name: str):
        method = getattr(store, name)

        def call(*args, **kwargs):
            called.add(name)
            return method(*args, **kwargs)
        return call

    for name in public:
        setattr(store, name, recorded(name))

    store.run_started("r1")
    assert store.going() == {"r1"}
    store.create_run("r1", "https://nordlys.example", {"n_leads": 4})
    store.update_run("r1", status="running", result_json={"leads": [
        {"company": {"domain": HALLSTA}, "person": {"name": KARIN}, "buying_group": [], "why": [f"{KARIN} is named"]}]})
    store.set_run_extras("r1", {"document_ids": ["d1"], "strategy": "auto"})
    store.set_run_strategy("r1", {"summary": "one play"})
    assert store.get_run("r1") and store.run_extras("r1") == {"document_ids": ["d1"], "strategy": "auto"}
    assert store.run_strategy("r1") == {"summary": "one play"} and store.list_runs() and store.run_sites() and store.active_run_ids() == ["r1"]
    assert store.count_runs_since("2000-01-01") == 1 and store.estimate_calibration() == (1.0, 1.0) and store.outcome_rows() == [] and store.calibration_pairs("company_fit") == [] and store.get_assessment("k", 7) is None and store.put_assessment("k", "acme.se", "{}") is None and store.get_assessment("k", 7) == "{}" and store.drop_assessment("k") is None and store.add_event("r1", "info", "one event") == 1
    assert store.events_after("r1", 0)
    store.put_payload(f"https://{HALLSTA}/team", f"https://{HALLSTA}/team", 200, "text/html", f"<p>{KARIN}</p>")
    store.put_payload("https://branschnytt.example/a", "https://branschnytt.example/a", 200, "text/html", f"<p>{KARIN}</p>")
    assert store.get_payload(f"https://{HALLSTA}/team")
    store.put_payload("https://gotland-glas.example/", "https://gotland-glas.example/", 200, "text/html", "<p>x</p>")
    assert store.drop_payload("https://gotland-glas.example/") == 1
    store.set_outcome("r1", "lead1", "won")
    assert store.get_outcomes("r1") == {"lead1": "won"} and store.person_hash(KARIN, HALLSTA)
    assert store.add_source("r1", "hit", lane="news", url="https://branschnytt.example/a", title=f"{KARIN} named") == 1
    assert store.sources_after("r1", 0) and store.source_counts("r1") == {"news": {"hit": 1}}
    assert store.erase_person(KARIN, HALLSTA) == 1 and store.is_erased(KARIN, HALLSTA)
    assert store.sources_after("r1", 0)[0]["title"] == ""                  # the erasure's scan ran under the guard too
    assert store.erased_scrub([KARIN], HALLSTA) and store.erased_scrub(["Nobody"], HALLSTA) is None
    assert store.holds_erased([KARIN], HALLSTA) and not store.holds_erased(["Nobody"], HALLSTA)
    assert store.without_erased("r1", HALLSTA, [KARIN, "Nobody"]) == ["[erased on request]", "Nobody"]
    assert store.erase_person_report("Nobody Atall-Testperson", "nowhere.example")["runs_rewritten"] == 0
    assert store.unfinished_erasures() == []
    assert len(store.company_entries(HALLSTA)) == 2
    handed: list[frozenset[str]] = []
    with store.tx() as db:      # the run that was going is handed both erasures
        store.erase_since(db, "r1", lambda _db, _scrub, domains: handed.append(domains))
    assert handed == [frozenset({HALLSTA}), frozenset({"nowhere.example"})]
    store.run_ended("r1")
    doc = store.add_document(name="deck.pptx", kind="customers", doc_type="pptx", size=10, sha256="a" * 64, text="Acme AB")
    assert store.list_documents() and store.get_document(doc["id"], with_text=True) and store.find_document_by_sha("a" * 64)
    assert store.documents_with_sha("a" * 64) and store.set_document_kind(doc["id"], "targets")
    assert store.set_document_text(doc["id"], "Acme AB\nBeta AB", "parsed") and store.documents_bytes() == 10
    assert store.delete_document(doc["id"])
    saved = store.save_seller_model("key-a", {"seller_name": "Nordlys"})
    assert store.seller_model(saved) == {"seller_name": "Nordlys"}
    assert store.latest_seller_model(content_key="key-a") and store.save_strategy("key-a", {"summary": "s"}) == 1
    assert store.latest_strategy(content_key="key-a", status="draft") and store.export_all()["runs"]
    assert store.export_counts() == {"runs": 1, "documents": 0}
    # a finished run's booking link and pages (K1)
    assert store.set_booking("r1", "calendly", "https://calendly.com/anna/30min", [("lead1", "AbCdEfGh_-123456", "f" * 64)])
    assert store.booking_link("r1") and store.booking_pages("r1")
    assert store.booking_page("r1", "lead1", "f" * 64, opening=True)["status"] == "opened"
    assert store.report_booking("r1", "lead1", "f" * 64, "invitee")["report_count"] == 1
    assert store.booking_verdicts("r1", {"AbCdEfGh_-123456": True}) == 1 and store.revoke_booking("r1") == 1
    assert not store.finish_delivered("r1") and store.mark_interrupted("r1") and store.reconcile_interrupted() == 0
    assert store.sweep(payload_days=0, result_days=0, now=datetime.now(timezone.utc) + timedelta(days=1))["runs"] == 1
    # the door a feature module's own table goes through (phiuto/tables.py)
    assert store.write("INSERT OR IGNORE INTO meta(key,value) VALUES('guard-probe','1')") == 1
    assert store.row("SELECT value FROM meta WHERE key='guard-probe'")["value"] == "1" and store.rows("SELECT key FROM meta")
    with store.tx() as db:
        db.execute("DELETE FROM meta WHERE key='guard-probe'")
    store.backup(tmp_path / "backups" / "guarded.sqlite3")
    store.close()
    assert called == public, f"not exercised under the guard: {sorted(public - called)}"


def test_readers_on_other_threads_never_turn_a_refused_write_into_a_half_done_one(settings):
    """The thread mix of the real server, and the symptom the guard above exists to prevent: with a
    cursor stepped outside the lock, a rollback can meet a statement still in progress, and a read can
    return rows a writer is in the middle of. Every refused write must stay refused and leave nothing."""
    store = Store(settings.db_path)
    for run_id in ("r1", "r2"):
        store.create_run(run_id, "https://nordlys.example", {})
    store.add_document(name="kunder.csv", kind="customers", doc_type="csv", size=10, sha256="c" * 64, doc_id="d1")
    stop, problems = threading.Event(), []

    def whole_ledgers() -> None:
        for run_id in ("r1", "r2"):
            seqs = [e["seq"] for e in store.events_after(run_id, 0)]
            if seqs != list(range(1, len(seqs) + 1)):
                problems.append(f"{run_id}: a reader saw the ledger as {seqs[-3:]}")

    reads = (whole_ledgers, lambda: store.get_run("r1"), store.list_documents, store.list_runs,
             lambda: store.latest_strategy(content_key="key-a"), lambda: store.is_erased(KARIN, HALLSTA))

    def read(call) -> None:
        while not stop.is_set():
            try:
                call()
            except Exception as exc:  # noqa: BLE001 — any exception on a plain read is the finding
                problems.append(f"a reader raised {type(exc).__name__}: {exc}")
                return
    readers = [threading.Thread(target=read, args=(call,)) for call in reads]
    for thread in readers:
        thread.start()
    try:
        for i in range(250):
            store.add_event("r1" if i % 2 else "r2", "info", f"event {i}")
            store.save_strategy("key-a", {"summary": f"version {i}"})
            for refused in (lambda: store.create_run("r1", "https://nordlys.example", {}),
                            lambda: store.add_document(name="again.csv", kind="customers", doc_type="csv",
                                                       sha256="d" * 64, doc_id="d1")):
                try:
                    refused()
                    problems.append("a taken id was accepted")
                except sqlite3.IntegrityError:
                    pass
            try:
                with store._tx() as db:                   # a write group whose second statement is refused
                    db.execute("INSERT INTO meta(key,value) VALUES('half','written')")
                    db.execute("INSERT INTO runs(id,created_at,updated_at,status,website) VALUES('r1','','','queued','')")
                problems.append("a taken run id was accepted inside a transaction")
            except sqlite3.IntegrityError:
                pass
    finally:
        stop.set()
        for thread in readers:
            thread.join(timeout=30)
    assert problems == []
    assert store._one("SELECT COUNT(*) AS n FROM meta WHERE key='half'")["n"] == 0, "a rolled-back write was kept"
    assert sorted(r["id"] for r in store.list_runs()) == ["r1", "r2"]
    assert [d["id"] for d in store.list_documents()] == ["d1"] and store.latest_strategy()["version"] == 250
    assert len(store.events_after("r1", 0)) + len(store.events_after("r2", 0)) == 250
    store.close()


def test_one_cached_page_can_be_dropped_the_moment_an_erased_person_is_found_on_it(settings):
    """``people.py`` calls this when a page it just fetched names somebody who asked to be erased:
    the person is dropped from the run, and the page must not sit in the cache until the sweep."""
    store = Store(settings.db_path)
    asked, answered = "https://hallsta-verkstad.example/team", "https://www.hallsta-verkstad.example/team/"
    store.put_payload(asked, answered, 200, "text/html", "<p>Karin Lindqvist-Testperson — VD</p>")
    store.put_payload("https://dalarna-mekan.example/", "https://dalarna-mekan.example/", 200, "text/html", "<p>x</p>")
    assert store.get_payload(asked) is not None
    assert store.drop_payload(answered) == 1, "the URL that ANSWERED finds the row the run asked for"
    assert store.get_payload(asked) is None
    assert store.drop_payload(answered) == 0 and store.drop_payload("https://never-fetched.example/") == 0
    assert store.get_payload("https://dalarna-mekan.example/") is not None, "only that one page"
    store.close()


# ── one rule for "this text names this person" ───────────────────────────────

@pytest.mark.parametrize("name", ["a", ".", " ", "1-2", "\u200bA"])
def test_a_name_too_short_to_tell_from_a_text_is_refused_and_nothing_is_written(store, name):
    with pytest.raises(ValueError, match="at least two letters"):
        store.erase_person_report(name, HALLSTA)
    assert store._one("SELECT 1 FROM erasure_index") is None and store.events_after(WORKSPACE_LEDGER, 0) == []


def test_a_short_name_takes_no_word_that_only_holds_its_letters(store):
    playbook = {"summary": "Sell quality lighting to hotels in Linköping", "segments": [{
        "name": "Hotel chains", "why": "Marie-Li's Li-ion fittings", "evidence": [
            {"url": "https://seller.example/li-ion-batteries", "quote": "Johan Lindberg, COO, liked our quality"}]}]}
    store.save_strategy("key-a", playbook, status="approved")
    page = "https://seller.example/cases"
    store.put_payload(page, page, 200, "text/html", '<ul class="x"><li>Alima Hotels</li></ul><style>li {}</style>')
    before = store.latest_strategy("key-a")
    for name in ("Li", "An Li"):
        assert store.erase_person_report(name, "x.example") == {
            "runs_rewritten": 0, "people_removed": 0, "payloads_purged": 0}
    assert store.latest_strategy("key-a") == before and store.get_payload(page) is not None


@pytest.mark.parametrize(("name", "text", "left"), [
    ("Li", "Ask Li—today.", "Ask [erased on request]—today."),
    ("Karin Lindqvist", "Ny vd—Karin Lindqvists val", "Ny vd—[erased on request]s val"),
    ("Karin Lindqvist", "Ansvarig utgivare: Lindqvist, Karin.", "Ansvarig utgivare: [erased on request]."),
    ("Karin Lindqvist", "Anna Lindqvist, Karin Berg", "Anna Lindqvist, Karin Berg"),
    ("Matti Virtanen", "Kysy Matti Virtanenille.", "Kysy [erased on request]ille."),
    ("Sinéad O’Prov", "Sinéad O'Prov, vd", "[erased on request], vd"),
    ("Anna-Karin Provberg", "Anna\u2011Karin Provberg, vd", "[erased on request], vd"),
    ("Anna Provberg", "Anna Prov\u00adberg, vd", "[erased on request], vd"),
    ("Karin Lindqvist", "Ring Karin Lindqvist 070-123 45 67 (k.lindqvist@x.example). Öppet 08.00–17.00.",
     "Ring [erased on request] [erased on request] ([erased on request]). Öppet 08.00–17.00."),
    ("Karin Lindqvist", "Mejla karin.lindqvist@x.example eller info@x.example",
     "Mejla [erased on request] eller info@x.example"),
    ("Karin Lindqvist", "https://linkedin.example/in/karin-lindqvist-1a2b", ""),
])
def test_what_names_the_person_goes_and_the_rest_stays_as_written(store, name, text, left):
    store.save_strategy("key-a", {"summary": text})
    report = store.erase_person_report(name, HALLSTA)
    assert store.latest_strategy("key-a")["summary"] == left
    assert report.get("versions_rewritten", 0) == (text != left), "the report says whether anything changed"


def test_an_unseen_character_in_a_name_hides_it_from_no_search(store):
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", result_json={"leads": [{"company": {"domain": HALLSTA},
                                                   "person": {"name": "Anna Prov\u00adberg"}}]})
    page = "https://branschnytt.example/a"
    store.put_payload(page, page, 200, "text/html", "<p>Anna Prov&shy;berg</p>")
    report = store.erase_person_report("Anna Provberg", HALLSTA)
    assert (report["people_removed"], report["payloads_purged"]) == (1, 1)


def test_an_index_entry_made_before_apostrophes_were_one_still_holds(store):
    old = "sinéad o’prov"                                   # as it was folded then: the typographic apostrophe kept
    store._run("INSERT INTO erasure_index(hash,created_at) VALUES(?,'')", (store._digest(store._pepper, old, HALLSTA),))
    assert store.is_erased("Sinéad O’Prov", HALLSTA) and store.holds_erased(["Sinéad O’Prov"], HALLSTA)


def test_the_report_counts_the_ledger_and_the_search_record_too(store):
    store.create_run("r1", "https://nordlys.example", {})
    store.add_event("r1", "info", f"{KARIN}: looked at")
    store.add_source("r1", "fetch", lane="web_search", title=f"{KARIN} vd")
    assert store.erase_person_report(KARIN, HALLSTA) == {
        "runs_rewritten": 0, "people_removed": 0, "payloads_purged": 0, "events_rewritten": 1, "sources_blanked": 1}


@pytest.mark.parametrize("fails", ["a later step", "the shared index"])
def test_an_erasure_that_stops_half_way_is_named_until_it_is_filed_again(settings, monkeypatch, fails):
    told: list[str] = []

    def locked(*_args):
        raise sqlite3.OperationalError("database is locked")

    store = Store(settings.db_path, on_erase=locked if fails == "the shared index" else told.append)
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", result_json={"leads": [{"company": {"domain": HALLSTA}, "person": {"name": KARIN}}]})
    if fails == "a later step":
        monkeypatch.setattr(store, "_erase_from_versions", locked)
    with pytest.raises(sqlite3.OperationalError):
        store.erase_person_report(KARIN, HALLSTA)
    assert store.unfinished_erasures() == [HALLSTA] and store.is_erased(KARIN, HALLSTA)
    if fails == "a later step":
        assert told == [store.person_hash(KARIN, HALLSTA)], "the shared index was told before the slow part"
    else:
        assert store.get_run("r1")["result"]["leads"][0]["person"] is None, "the local erasure still happened"
    assert "Karin" not in str([tuple(row) for row in store.rows("SELECT key, value FROM meta")])     # never the name
    monkeypatch.undo()
    store._on_erase = told.append
    store.erase_person_report(KARIN, HALLSTA)
    assert store.unfinished_erasures() == [] and store.get_run("r1")["result"]["leads"][0]["person"] is None
    store.close()
