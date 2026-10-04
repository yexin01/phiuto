"""Stress test ST-04: Booking engine concurrency race and atomic gate verification.

Verifies:
1. 50 concurrent reports on the same booking page:
   - No lost report counts (report_count exactly equals 50).
   - Up to MAX_REPORTED_INVITEES (3) distinct invitees kept without list corruption.
   - Zero 'database is locked' errors.
2. Concurrent booking verification gate contention:
   - Exactly one verification runs per scout; concurrent attempts receive 409 booking_verify_busy.
3. Concurrent page opening status transition:
   - First open moves 'issued' -> 'opened'; subsequent opens remain 'opened'.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import pytest

from phiuto.booking import MAX_REPORTED_INVITEES
from phiuto.store import Store
from phiuto.api.deps import CalendlyGate


@pytest.mark.anyio
async def test_concurrent_booking_reports_count_and_invitees(tmp_path: Path):
    """50 concurrent reports on the same booking page must maintain atomic counts and capped invitees."""
    db_file = tmp_path / "booking_concurrency.db"
    store = Store(db_file)

    run_id = "run_booking_01"
    lead_id = "lead_01"
    ref = "ref_test_01"
    token_hash = "hash_token_01"

    # Set up booking page
    store.create_run(run_id, "https://seller.example", {"mode": "test"})
    store.set_booking(
        run_id=run_id,
        provider="calendly",
        url="https://calendly.com/seller/30min",
        pages=[(lead_id, ref, token_hash)],
    )

    async def send_report(idx: int):
        invitee_uri = f"https://api.calendly.com/scheduled_events/evt_{idx % 5}/invitees/inv_{idx % 5}"
        return await asyncio.to_thread(
            store.report_booking,
            run_id=run_id,
            lead_id=lead_id,
            token_hash=token_hash,
            invitee=invitee_uri,
        )

    # Dispatch 50 concurrent reports
    tasks = [send_report(i) for i in range(50)]
    results = await asyncio.gather(*tasks)

    assert all(r is not None for r in results)

    # Check final state
    page = store.booking_page(run_id, lead_id, token_hash)
    assert page is not None
    assert page["report_count"] == 50, f"Expected 50 reports, got {page['report_count']}"
    assert page["status"] == "reported_unverified"
    assert len(page["invitees"]) <= MAX_REPORTED_INVITEES
    assert len(page["invitees"]) == min(5, MAX_REPORTED_INVITEES)

    store.close()


@pytest.mark.anyio
async def test_concurrent_page_opening_status_atomic(tmp_path: Path):
    """20 concurrent opens on an 'issued' page atomically transition it to 'opened'."""
    db_file = tmp_path / "booking_opening.db"
    store = Store(db_file)

    run_id = "run_open_01"
    lead_id = "lead_01"
    ref = "ref_open_01"
    token_hash = "hash_open_01"

    store.create_run(run_id, "https://seller.example", {})
    store.set_booking(
        run_id=run_id,
        provider="calendly",
        url="https://calendly.com/seller/30min",
        pages=[(lead_id, ref, token_hash)],
    )

    # Verify initial status
    initial_page = store.booking_page(run_id, lead_id, token_hash, opening=False)
    assert initial_page is not None
    assert initial_page["status"] == "issued"

    async def open_page():
        return await asyncio.to_thread(
            store.booking_page,
            run_id=run_id,
            lead_id=lead_id,
            token_hash=token_hash,
            opening=True,
        )

    # 20 concurrent openings
    tasks = [open_page() for _ in range(20)]
    opened_pages = await asyncio.gather(*tasks)

    assert all(p is not None for p in opened_pages)
    final_page = store.booking_page(run_id, lead_id, token_hash, opening=False)
    assert final_page is not None
    assert final_page["status"] == "opened"

    store.close()


def test_calendly_gate_concurrency_race():
    """Verify that CalendlyGate strictly prevents concurrent verifications for the same scout."""
    gate = CalendlyGate(at_once=2)

    scout_ref_1 = "scout_ref_alpha"
    scout_ref_2 = "scout_ref_beta"

    # First claim on scout 1 must succeed
    assert gate.claim(scout_ref_1) is True

    # Second concurrent claim on scout 1 must fail (409 booking_verify_busy)
    assert gate.claim(scout_ref_1) is False

    # Claim on scout 2 succeeds (different scout)
    assert gate.claim(scout_ref_2) is True

    # Releasing scout 1 allows a subsequent claim
    gate.release(scout_ref_1)
    assert gate.claim(scout_ref_1) is True

    gate.release(scout_ref_1)
    gate.release(scout_ref_2)
