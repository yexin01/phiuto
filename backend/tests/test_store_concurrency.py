"""Stress test ST-01: SQLite WAL concurrency, transaction isolation, and lock contention.

Verifies that concurrent multi-tenant runs, event logging, payload caching,
and status updates execute without 'database is locked' errors or integrity failures.
Zero network egress, completely offline.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import pytest
from phiuto.store import Store


@pytest.mark.anyio
async def test_concurrent_store_writes_no_deadlocks(tmp_path: Path):
    """Stress 20 concurrent workers writing 500 total events and runs simultaneously."""
    db_file = tmp_path / "concurrent_workspace.db"
    store = Store(db_file)

    num_workers = 20
    events_per_worker = 25

    # Initialize runs first
    for w in range(num_workers):
        run_id = f"run_{w:04d}"
        store.create_run(run_id, f"https://company{w}.example", {"mode": "test"})

    async def worker_task(worker_id: int):
        run_id = f"run_{worker_id:04d}"
        for i in range(events_per_worker):
            await asyncio.to_thread(
                store.add_event,
                run_id=run_id,
                kind="progress",
                message=f"Worker {worker_id} event {i}",
                data={"step": i, "worker": worker_id},
            )
            if i % 5 == 0:
                await asyncio.to_thread(
                    store.update_run,
                    run_id=run_id,
                    stage=f"stage_{i}",
                )
            await asyncio.sleep(0.001)

    # Launch all 20 workers simultaneously
    tasks = [worker_task(w) for w in range(num_workers)]
    await asyncio.gather(*tasks)

    # Verification: Each run must have exactly events_per_worker events in order
    for w in range(num_workers):
        run_id = f"run_{w:04d}"
        events = store.events_after(run_id, 0)
        assert len(events) == events_per_worker, f"Worker {w} missing events (got {len(events)})"
        for idx, ev in enumerate(events, start=1):
            assert ev["seq"] == idx
            assert ev["data"]["worker"] == w

    # Verify PRAGMA integrity
    row = store._one("PRAGMA integrity_check")
    assert row is not None
    assert row[0] == "ok"
    store.close()


@pytest.mark.anyio
async def test_concurrent_mixed_reads_writes_payloads(tmp_path: Path):
    """Stress concurrent writes and reads to the payload cache and event ledger."""
    db_file = tmp_path / "mixed_workspace.db"
    store = Store(db_file)

    async def payload_writer(writer_id: int):
        for i in range(15):
            url = f"https://site{writer_id}.example/page/{i}"
            body = f"<html><body>Content from writer {writer_id} item {i}</body></html>"
            await asyncio.to_thread(
                store.put_payload,
                url=url,
                final_url=url,
                status=200,
                content_type="text/html",
                body=body,
            )
            await asyncio.sleep(0.001)

    async def payload_reader(reader_id: int):
        reads_completed = 0
        for i in range(15):
            url = f"https://site{reader_id}.example/page/{i}"
            payload = await asyncio.to_thread(store.get_payload, url)
            if payload is not None:
                assert payload["status"] == 200
                reads_completed += 1
            await asyncio.sleep(0.001)
        return reads_completed

    # Concurrently write and read across 10 writers and 10 readers
    writers = [payload_writer(w) for w in range(10)]
    readers = [payload_reader(r) for r in range(10)]

    await asyncio.gather(*writers, *readers)

    # After completion, verify all 150 payloads were successfully persisted
    count_row = store._one("SELECT count(*) FROM payloads")
    assert count_row is not None
    assert count_row[0] == 150

    row = store._one("PRAGMA integrity_check")
    assert row is not None
    assert row[0] == "ok"
    store.close()


def test_sqlite_pragmas_enforced(tmp_path: Path):
    """Verify that all production PRAGMAs are active."""
    db_file = tmp_path / "pragmas.db"
    store = Store(db_file)

    journal_mode = store._one("PRAGMA journal_mode")[0].lower()
    assert journal_mode == "wal", f"Expected WAL mode, got {journal_mode}"

    busy_timeout = store._one("PRAGMA busy_timeout")[0]
    assert busy_timeout >= 5000, f"Expected busy_timeout >= 5000, got {busy_timeout}"

    secure_delete = store._one("PRAGMA secure_delete")[0]
    assert secure_delete == 1, f"Expected secure_delete=1, got {secure_delete}"

    store.close()
