"""Standing scouts (``watch.py``, docs/adr/0025): approval, ceilings, claims, settling, what a repeat run delivers, the
local routes and the command line. Clocks are passed in; nothing waits for one. The unit tests stand in for the admission
path with a ``Starter`` that writes run rows; the end-to-end ones run the real engine on the synthetic web."""

from __future__ import annotations

import asyncio
import json
import threading
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import phiuto.config as config
import phiuto.hosting as hosting_module
from phiuto import continuation, localprofile, understand, watch
from phiuto.__main__ import main
from phiuto.discover import Discovery
from phiuto.doctor import _optional
from phiuto.engine import Engine
from phiuto.hosting import Hosting, HostingConfigError, load_hosting
from phiuto.models import ModelField, ProductModel, RunOptions
from phiuto.offline import OfflineLLM
from phiuto.store import Store
from phiuto.tenancy import LOCAL, RunRefused, Runs, claim_run, open_tenancy, release_run, with_saved_defaults
from phiuto.urls import seller_key
from tests.conftest import CSRF, SITE, await_status, hosted_config, join, service_secret, wait_until

NOW = datetime(2030, 1, 10, 9, 0, tzinfo=timezone.utc)
WEEK = timedelta(days=7)
SITE_URL = "https://nordlys.example/"
TERMS = watch.Terms(cadence_days=7, budget_eur=2.0, max_minutes=10.0, month_cap_eur=10.0)


def product_model(offer: str = "CSRD reporting software") -> ProductModel:
    return ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value=offer),
                        category=ModelField(value="software"))


def save_profile(settings, profile: dict) -> None:
    """The local workspace's saved run defaults, as the account page leaves them."""
    localprofile.write_private(localprofile.workspace_file(settings), json.dumps({"profile": profile}).encode())


def finished_run(store: Store, run_id: str = "a1b2c3d4e5f6", *, options: RunOptions | None = None,
                 extras: dict | None = None, rejected: tuple = (), website: str = SITE_URL,
                 playbook: dict | None = None) -> str:
    store.create_run(run_id, website, (options or RunOptions()).model_dump())
    store.update_run(run_id, status="done", model_json=product_model().model_dump(),
                     result_json={"leads": [], "rejected": list(rejected)})
    if playbook:
        store.set_run_strategy(run_id, playbook)
    if extras:
        store.set_run_extras(run_id, extras)
    return run_id


def scout(store: Store, settings, run_id: str = "a1b2c3d4e5f6", terms: watch.Terms = TERMS, **run) -> str:
    """A scout on a synthetic finished run, due one cadence after ``NOW``."""
    finished_run(store, run_id, **run)
    return watch.create(store, settings, run_id, terms, confirm=True, now=NOW)


class Starter:
    """The admission path's stand-in: writes a live run row and remembers what it was asked."""

    def __init__(self, store: Store, delay_s: float = 0.0) -> None:
        self.store, self.delay_s, self.calls = store, delay_s, []

    def __call__(self, website, options, extras) -> str:
        run_id = f"{len(self.calls) + 1:012x}"
        self.calls.append((run_id, website, options, extras))
        threading.Event().wait(self.delay_s)
        self.store.create_run(run_id, website, options.model_dump())
        self.store.set_run_extras(run_id, extras)
        self.store.update_run(run_id, status="running")
        return run_id

    def end(self, run_id: str, status: str = "done", *, leads: int = 1, cost: float = 1.0,
            termination: str = "target_met") -> None:
        self.store.update_run(run_id, status=status, result_json={
            "leads": [{}] * leads, "rejected": [], "total_cost_eur": cost, "gap_report": {"termination": termination}})
        watch.run_ended(self.store, run_id, cost)


def tick(store: Store, settings, starter: Starter, moment: datetime) -> list[str]:
    return [t.outcome for t in watch.run_due(store, settings, starter, now=moment)]


def row(store: Store, watch_id: str) -> dict:
    return dict(store.row("SELECT * FROM watches WHERE id=?", (watch_id,)))


def slots(store: Store) -> list[dict]:
    return [dict(r) for r in store.rows("SELECT * FROM watch_runs ORDER BY scheduled_at, watch_id")]


def refused(code: str, call) -> str:
    with pytest.raises(watch.WatchRefused) as caught:
        call()
    assert caught.value.code == code, str(caught.value)
    return str(caught.value)


# ── approval ─────────────────────────────────────────────────────────────────


def test_keeping_a_run_scouting_needs_a_finished_run_and_an_explicit_confirmation(store, settings):
    def keep(run_id: str, confirm: bool = True):
        return watch.create(store, settings, run_id, TERMS, confirm=confirm, now=NOW)

    refused("not_found", lambda: keep("ffffffffffff"))
    for n, status in enumerate(("running", "awaiting_user", "failed", "cancelled", "interrupted")):
        run_id = finished_run(store, f"{n + 1:012d}")
        store.update_run(run_id, status=status)
        refused("not_finished", lambda: keep(run_id))

    run_id = finished_run(store)
    said = refused("confirm_needed", lambda: keep(run_id, confirm=False))
    for part in ("every 7 days", "€2.00", "10 minutes", "€10.00 in a calendar month", "€20.00", "sends nothing"):
        assert part in said
    assert store.row("SELECT COUNT(*) AS n FROM watches")["n"] == 0
    assert store.latest_seller_model(status="approved") is None, "asking for the terms approved nothing"

    watch_id = keep(run_id)
    stored = row(store, watch_id)
    assert stored["state"] == "active" and stored["next_due_at"] == (NOW + WEEK).isoformat()
    assert stored["source_run_id"] == run_id and stored["model_id"]
    refused("already_watched", lambda: keep(run_id))


@pytest.mark.parametrize("over", [
    {"cadence_days": 3}, {"budget_eur": 0.1}, {"budget_eur": 30.0, "month_cap_eur": 20.0},
    {"budget_eur": float("nan")}, {"max_minutes": 0}, {"max_minutes": 999}, {"month_cap_eur": 1.0},
    {"month_cap_eur": 21.0}, {"month_cap_eur": float("inf")},
])
def test_terms_outside_their_bounds_are_refused(store, settings, over):
    run_id = finished_run(store)
    refused("bad_terms", lambda: watch.create(store, settings, run_id, replace(TERMS, **over), confirm=True, now=NOW))


def test_what_was_left_out_of_the_terms_comes_from_the_run_and_the_ceiling(store, settings):
    run = {"options": {"budget_eur": 3.0, "max_minutes": 12.0}}
    assert watch.default_terms(store, settings, run) == watch.Terms(7, 3.0, 12.0, 15.0)
    assert watch.default_terms(store, settings, None, 1).month_cap_eur == settings.unattended_month_eur


def test_a_continuation_is_offered_the_ceilings_the_search_was_first_given(store, settings):
    """A continuation's own are what the stopped run had left: a scout given 80 cents finds nobody."""
    finished_run(store, "a" * 12, options=RunOptions(budget_eur=3.0, max_minutes=12.0))
    left = RunOptions(budget_eur=0.8, max_minutes=2.0)
    finished_run(store, "b" * 12, options=left, extras={"continues": "a" * 12})
    finished_run(store, "c" * 12, options=left, extras={"continues": "b" * 12})
    offered = lambda run_id: watch.default_terms(store, settings, store.get_run(run_id))
    assert offered("b" * 12) == offered("c" * 12) == watch.Terms(7, 3.0, 12.0, 15.0)
    finished_run(store, "d" * 12, options=left, extras={"continues": "9" * 12})
    assert offered("d" * 12).budget_eur == settings.budget_eur, "the first run is gone: the workspace's own"


def test_a_budget_the_workspaces_own_ceiling_never_allows_is_refused(store, settings):
    run_id = finished_run(store)
    for ceiling in ({"day_eur": 1.0}, {"month_eur": 1.9}):
        said = refused("bad_terms", lambda: watch.create(store, replace(settings, **ceiling), run_id, TERMS,
                                                         confirm=False, now=NOW))
        assert "could never run" in said
    within = replace(settings, day_eur=2.0)
    watch_id = watch.create(store, within, run_id, TERMS, confirm=True, now=NOW)
    refused("bad_terms", lambda: watch.change(store, within, watch_id, budget_eur=2.5))


def test_one_search_is_kept_once_whichever_of_its_runs_is_asked_about(store, settings):
    watch_id = scout(store, settings)
    finished_run(store, "b" * 12, extras={"watch_id": watch_id})                    # a run the scout started
    finished_run(store, "c" * 12, extras={"continues": "b" * 12})                   # what continued it
    finished_run(store, "d" * 12, extras={"continues": "a1b2c3d4e5f6"})             # and what continued the kept run
    for run_id in ("b" * 12, "c" * 12, "d" * 12):
        refused("already_watched", lambda: watch.create(store, settings, run_id, TERMS, confirm=True, now=NOW))
    watch.remove(store, watch_id)
    assert watch.create(store, settings, "c" * 12, TERMS, confirm=True, now=NOW)


def test_the_terms_say_when_a_scout_will_search_with_other_versions_than_its_run(store, settings):
    ask = lambda run_id: refused("confirm_needed", lambda: watch.create(store, settings, run_id, TERMS, confirm=False,
                                                                        now=NOW))
    run_id = finished_run(store)
    assert "approved last" not in ask(run_id), "nothing is approved: the run's own model is"
    store.save_seller_model("k", {**product_model().model_dump(), "seller_site": "nordlys.example"}, status="approved")
    assert "approved last" not in ask(run_id), "the same model"
    store.save_seller_model("k", {**product_model("Something else").model_dump(), "seller_site": "nordlys.example"},
                            status="approved")
    assert "the Product Model and playbook you approved last for this site, not with what this run used" in ask(run_id)


def test_a_workspace_holds_only_so_many_and_memory_must_be_on(store, settings):
    scout(store, replace(settings, watch_max=1))
    second = finished_run(store, "b" * 12)
    refused("too_many", lambda: watch.create(store, replace(settings, watch_max=1), second, TERMS, confirm=True, now=NOW))
    refused("memory_off", lambda: watch.create(store, replace(settings, memory=False), second, TERMS, confirm=True,
                                               now=NOW))


def test_keeping_a_run_approves_what_it_searched_with_only_where_nothing_was_approved(store, settings):
    watch_id = scout(store, settings)
    approved = store.latest_seller_model(status="approved", site="nordlys.example")
    assert approved and approved["offer"]["value"] == "CSRD reporting software"
    assert row(store, watch_id)["model_id"] == approved["id"]

    store.save_seller_model("k", {**product_model("Something else").model_dump(), "seller_site": "nordlys.example"},
                            status="approved")
    second = finished_run(store, "b" * 12)
    other = watch.create(store, settings, second, TERMS, confirm=True, now=NOW)
    latest = store.latest_seller_model(status="approved", site="nordlys.example")
    assert latest["offer"]["value"] == "Something else", "the run's own model was not approved over the seller's"
    assert row(store, other)["model_id"] == latest["id"]


# ── claims and ceilings ──────────────────────────────────────────────────────


def test_nothing_runs_before_it_is_due_and_a_slot_runs_once(store, settings):
    watch_id = scout(store, settings)
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK - timedelta(seconds=1)) == []
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]
    assert tick(store, settings, starter, NOW + WEEK) == []
    starter.end("000000000001")
    assert tick(store, settings, starter, NOW + WEEK) == [] and len(starter.calls) == 1

    # even a due date put back to a slot that already ran starts nothing
    store.write("UPDATE watches SET next_due_at=? WHERE id=?", ((NOW + WEEK).isoformat(), watch_id))
    assert tick(store, settings, starter, NOW + WEEK) == [] and len(starter.calls) == 1
    assert row(store, watch_id)["running_run_id"] == "" and len(slots(store)) == 1


def test_two_tickers_at_once_start_one_run(store, settings, monkeypatch):
    scout(store, settings)
    starter = Starter(store, delay_s=0.2)
    both, outcomes = threading.Barrier(2), []

    def about_to_claim(_store) -> bool:
        both.wait(10)                   # both have seen the scout due before either claims it
        return False

    monkeypatch.setattr(watch, "_busy", about_to_claim)

    def ticker() -> None:
        own = Store(settings.db_path)
        outcomes.extend(tick(own, settings, starter, NOW + WEEK))
        own.close()

    threads = [threading.Thread(target=ticker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert outcomes == ["started"] and len(starter.calls) == 1 and len(slots(store)) == 1


def test_the_reservation_stands_before_the_start_and_is_replaced_by_what_the_run_cost(store, settings):
    watch_id = scout(store, settings)
    seen = []
    starter = Starter(store)

    def looking(website, options, extras):
        seen.append([(s["reserved_eur"], s["settled"]) for s in slots(store)])
        return starter(website, options, extras)

    assert [t.outcome for t in watch.run_due(store, settings, looking, now=NOW + WEEK)] == ["started"]
    assert seen == [[(2.0, 0)]], "the whole budget was reserved before anything was started"
    assert watch.listing(store, settings, NOW + WEEK)["month_spent_eur"] == 2.0
    starter.end("000000000001", leads=3, cost=0.75)
    view = watch.listing(store, settings, NOW + WEEK)
    assert view["month_spent_eur"] == 0.75
    assert view["watches"][0]["last_new_count"] == 3 and view["watches"][0]["last_outcome"] == "done"
    assert row(store, watch_id)["last_run_id"] == "000000000001" and row(store, watch_id)["running_run_id"] == ""
    watch.run_ended(store, "000000000001", 9.0)                  # said twice: settled once
    assert watch.listing(store, settings, NOW + WEEK)["month_spent_eur"] == 0.75


def test_a_month_cap_skips_the_slot_and_the_next_month_starts_again(store, settings):
    watch_id = scout(store, settings, terms=replace(TERMS, month_cap_eur=3.0))
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]
    starter.end("000000000001", cost=1.5)
    assert tick(store, settings, starter, NOW + 2 * WEEK) == ["month_cap"]       # 1.5 spent + 2.0 asked > 3.0
    assert len(starter.calls) == 1 and row(store, watch_id)["running_run_id"] == ""
    skipped = slots(store)[-1]
    assert (skipped["outcome"], skipped["reserved_eur"], skipped["settled"]) == ("month_cap", 0.0, 1)
    listed = watch.listing(store, settings, NOW + 2 * WEEK)["watches"][0]
    assert (listed["last_outcome"], listed["last_new_count"]) == ("month_cap", None), "the slot skipped found nobody"
    assert listed["last_run_id"] == "000000000001" and row(store, watch_id)["last_new_count"] is not None
    assert row(store, watch_id)["state"] == "active" and row(store, watch_id)["failures"] == 0
    assert tick(store, settings, starter, NOW + 4 * WEEK) == ["started"], "February has its own ceiling"


def test_all_scouts_together_stay_under_the_unattended_ceiling(store, settings):
    tight = replace(settings, unattended_month_eur=3.0)
    terms = replace(TERMS, month_cap_eur=3.0)
    scout(store, tight, terms=terms)
    scout(store, tight, "b" * 12, terms=terms)
    starter = Starter(store)
    assert tick(store, tight, starter, NOW + WEEK) == ["started", "busy"], "one standing run at a time"
    starter.end("000000000001", cost=1.5)
    assert tick(store, tight, starter, NOW + WEEK) == ["workspace_cap"]
    assert len(starter.calls) == 1
    assert sum(s["cost_eur"] for s in slots(store)) == 1.5


def test_a_tick_that_dies_keeps_the_reservation_and_frees_the_scout_after_its_lease(store, settings):
    watch_id = scout(store, settings)

    def dies(*_args):
        raise KeyboardInterrupt          # not an Exception: as if the process ended here

    with pytest.raises(KeyboardInterrupt):
        watch.run_due(store, settings, dies, now=NOW + WEEK)
    assert row(store, watch_id)["running_run_id"].startswith("claim:")
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK + timedelta(seconds=60)) == []
    assert slots(store)[0]["settled"] == 0, "inside its lease the claim is left alone"
    assert watch.listing(store, settings, NOW + WEEK)["month_spent_eur"] == 2.0

    watch.reconcile(store, NOW + WEEK + timedelta(seconds=300))
    slot = slots(store)[0]
    assert (slot["outcome"], slot["settled"], slot["cost_eur"]) == ("abandoned", 1, 2.0)
    assert row(store, watch_id)["running_run_id"] == "" and row(store, watch_id)["failures"] == 1
    assert tick(store, settings, starter, NOW + WEEK + timedelta(seconds=300)) == [], "that slot is spent"
    assert tick(store, settings, starter, NOW + 2 * WEEK) == ["started"]


def test_a_run_nobody_works_on_is_closed_after_its_lease_and_one_somebody_holds_is_not(store, settings):
    scout(store, settings)
    starter = Starter(store)
    tick(store, settings, starter, NOW + WEEK)
    past = NOW + WEEK + timedelta(hours=3)

    held = claim_run(store.path.parent, "000000000001")
    watch.reconcile(store, past)
    assert store.get_run("000000000001")["status"] == "running" and slots(store)[0]["settled"] == 0
    release_run(store.path.parent, "000000000001", held)

    watch.reconcile(store, NOW + WEEK + timedelta(minutes=5))
    assert slots(store)[0]["settled"] == 0, "inside its lease it may not have claimed its run yet"
    watch.reconcile(store, past)
    assert store.get_run("000000000001")["status"] == "interrupted"
    assert (slots(store)[0]["outcome"], slots(store)[0]["cost_eur"]) == ("interrupted", 2.0)


def test_a_run_that_is_still_live_is_not_settled_by_a_shutdown(store, settings):
    scout(store, settings)
    starter = Starter(store)
    tick(store, settings, starter, NOW + WEEK)
    watch.run_ended(store, "000000000001", 0.1)          # the row still says running: its ending is not written
    assert slots(store)[0]["settled"] == 0


def test_three_failures_in_a_row_pause_the_scout_and_a_good_run_starts_the_count_again(store, settings):
    watch_id = scout(store, settings, terms=replace(TERMS, cadence_days=1, budget_eur=0.5, month_cap_eur=20.0))
    starter = Starter(store)

    def once(day: int, **ending) -> None:
        assert tick(store, settings, starter, NOW + timedelta(days=day)) == ["started"]
        starter.end(starter.calls[-1][0], cost=0.1, **ending)

    once(1, status="failed")
    once(2, status="interrupted")                        # the server restarted: says nothing about the scout
    assert row(store, watch_id)["failures"] == 1
    once(3, leads=0)                                     # nothing new is no failure
    assert row(store, watch_id)["failures"] == 0 and slots(store)[-1]["outcome"] == "nothing_new"
    once(4, status="failed")
    once(5, status="cancelled")                          # somebody's choice: neither counts nor resets
    once(6, leads=0, termination="error")                # "done", but the engine says its own side broke
    assert row(store, watch_id)["state"] == "active" and row(store, watch_id)["failures"] == 2
    once(7, status="failed")
    stored = row(store, watch_id)
    assert (stored["state"], stored["reason"]) == ("paused", "failures")
    assert tick(store, settings, starter, NOW + timedelta(days=8)) == []
    watch.resume(store, watch_id, NOW + timedelta(days=8))
    assert row(store, watch_id)["failures"] == 0
    assert tick(store, settings, starter, NOW + timedelta(days=8)) == ["started"]


def test_a_run_its_own_ceiling_stopped_before_it_found_anyone_is_not_nothing_new(store, settings):
    watch_id = scout(store, settings, terms=replace(TERMS, cadence_days=1, budget_eur=0.5, month_cap_eur=20.0))
    starter = Starter(store)
    endings = [(0, "budget_ceiling"), (2, "budget_ceiling"), (0, "budget_ceiling"), (0, "wall_clock_ceiling"),
               (0, "budget_ceiling")]
    for day, (leads, termination) in enumerate(endings, 1):
        assert tick(store, settings, starter, NOW + timedelta(days=day)) == ["started"]
        starter.end(starter.calls[-1][0], leads=leads, termination=termination, cost=0.1)
    assert [s["outcome"] for s in slots(store)] == ["budget_ceiling", "done", "budget_ceiling", "wall_clock_ceiling",
                                                    "budget_ceiling"], "one that found someone first is a good run"
    [view] = watch.listing(store, settings, NOW + timedelta(days=6))["watches"]
    assert (view["state"], view["last_outcome"]) == ("paused", "budget_ceiling")
    assert "budget or time limit" in view["reason"]


def test_the_runs_that_found_someone_stay_within_reach(store, settings):
    """A company is delivered once: after two empty weeks its run was three links back in the list of all runs."""
    scout(store, settings, terms=replace(TERMS, cadence_days=1, budget_eur=0.5, month_cap_eur=20.0))
    starter = Starter(store)
    for day, leads in enumerate((3, 0, 1, 0, 0), 1):
        assert tick(store, settings, starter, NOW + timedelta(days=day)) == ["started"]
        starter.end(starter.calls[-1][0], leads=leads, cost=0.1)
    found = lambda: [(r["run_id"], r["new_count"]) for r in
                     watch.listing(store, settings, NOW + WEEK)["watches"][0]["found"]]
    assert found() == [("000000000003", 1), ("000000000001", 3)]
    store.write("DELETE FROM runs WHERE id=?", ("000000000003",))
    assert found() == [("000000000001", 3)], "a run that is gone is not linked"


def test_a_start_that_fails_counts_and_costs_nothing(store, settings):
    watch_id = scout(store, settings)

    def broken(*_args):
        raise OSError("disk")

    assert [t.outcome for t in watch.run_due(store, settings, broken, now=NOW + WEEK)] == ["failed"]
    assert (slots(store)[0]["outcome"], slots(store)[0]["cost_eur"]) == ("not_started", 0.0)
    assert row(store, watch_id)["failures"] == 1 and row(store, watch_id)["running_run_id"] == ""


def test_a_busy_workspace_gives_the_slot_back(store, settings):
    watch_id = scout(store, settings)
    due = row(store, watch_id)["next_due_at"]

    def full(*_args):
        raise RunRefused("workspace_busy", "one at a time")

    assert [t.outcome for t in watch.run_due(store, settings, full, now=NOW + WEEK)] == ["busy"]
    assert slots(store) == [] and row(store, watch_id)["next_due_at"] == due
    assert row(store, watch_id)["running_run_id"] == "" and row(store, watch_id)["failures"] == 0

    # a run of this workspace somebody is executing (the server's, seen by a cron tick) holds the scout back too
    store.create_run("c" * 12, SITE_URL, {})
    held = claim_run(store.path.parent, "c" * 12)
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["busy"] and starter.calls == [] and slots(store) == []
    release_run(store.path.parent, "c" * 12, held)
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]


def test_a_full_spend_ceiling_gives_the_slot_back_and_is_not_a_failure(store, settings, caplog):
    watch_id = scout(store, settings)
    due = row(store, watch_id)["next_due_at"]

    def over(*_args):
        raise RunRefused("spend_ceiling", "today is full")

    for day in range(3):
        assert [t.outcome for t in watch.run_due(store, settings, over, now=NOW + WEEK + timedelta(days=day))] == [
            "spend_ceiling"]
    assert slots(store) == [] and row(store, watch_id)["next_due_at"] == due
    assert (row(store, watch_id)["state"], row(store, watch_id)["failures"]) == ("active", 0)
    [view] = watch.listing(store, settings, NOW + WEEK)["watches"]
    assert "leaves no room" in view["reason"], "the scout says why it does not run"
    assert caplog.text.count("spending ceiling has no room") == 1, "and the log says it once, not every five minutes"
    assert tick(store, settings, Starter(store), NOW + 2 * WEEK) == ["started"]
    assert row(store, watch_id)["reason"] == ""


def test_without_a_key_nothing_is_claimed(store, settings):
    watch_id = scout(store, settings)
    assert watch.run_due(store, replace(settings, offline=False, openai_api_key=""), Starter(store),
                         now=NOW + WEEK) == []
    assert slots(store) == [] and row(store, watch_id)["next_due_at"] == (NOW + WEEK).isoformat()


def test_missed_slots_are_not_made_up_one_by_one(store, settings):
    watch_id = scout(store, settings)
    starter = Starter(store)
    late = NOW + 5 * WEEK + timedelta(days=2)
    assert tick(store, settings, starter, late) == ["started"]
    starter.end("000000000001")
    assert tick(store, settings, starter, late) == []
    assert row(store, watch_id)["next_due_at"] == (NOW + 6 * WEEK).isoformat()


# ── what changes need the seller ─────────────────────────────────────────────


def test_a_newly_approved_version_or_a_missing_one_waits_for_a_new_approval(store, settings):
    watch_id = scout(store, settings)
    store.save_seller_model("k", {**product_model("New offer").model_dump(), "seller_site": "nordlys.example"},
                            status="approved")
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["needs_approval"]
    assert starter.calls == [] and slots(store) == []
    assert (row(store, watch_id)["state"], row(store, watch_id)["reason"]) == ("needs_approval", "versions_changed")
    said = refused("confirm_needed", lambda: watch.approve(store, settings, watch_id, confirm=False, now=NOW + WEEK))
    assert "you approved last" in said
    watch.approve(store, settings, watch_id, confirm=True, now=NOW + WEEK)
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]
    starter.end("000000000001")

    store.write("DELETE FROM seller_models WHERE status='approved'")
    assert tick(store, settings, starter, NOW + 2 * WEEK) == ["needs_approval"]
    refused("no_model", lambda: watch.approve(store, settings, watch_id, confirm=True, now=NOW + 2 * WEEK))


def test_raising_waits_for_approval_lowering_applies_and_pause_is_no_way_around_it(store, settings):
    watch_id = scout(store, settings)
    watch.change(store, settings, watch_id, budget_eur=1.0, cadence_days=14, month_cap_eur=5.0)
    assert row(store, watch_id)["state"] == "active" and row(store, watch_id)["budget_eur"] == 1.0

    for raised in ({"budget_eur": 1.5}, {"max_minutes": 11.0}, {"month_cap_eur": 6.0}, {"cadence_days": 7}):
        other = scout(store, settings, f"{len(raised)}{next(iter(raised))[:11]:0<11}"[:12])
        watch.change(store, settings, other, budget_eur=1.0, cadence_days=14, month_cap_eur=5.0, max_minutes=10.0)
        watch.change(store, settings, other, **raised)
        assert (row(store, other)["state"], row(store, other)["reason"]) == ("needs_approval", "ceiling_raised"), raised
        watch.remove(store, other)

    watch.change(store, settings, watch_id, budget_eur=2.0)
    watch.pause(store, watch_id)
    assert row(store, watch_id)["state"] == "needs_approval"
    refused("needs_approval", lambda: watch.resume(store, watch_id, NOW))
    refused("not_active", lambda: watch.run_now(store, watch_id, NOW))
    assert tick(store, settings, Starter(store), NOW + 3 * WEEK) == []
    watch.approve(store, settings, watch_id, confirm=True, now=NOW)
    assert row(store, watch_id)["state"] == "active"
    refused("nothing_to_approve", lambda: watch.approve(store, settings, watch_id, confirm=True, now=NOW))


def test_a_longer_cadence_moves_the_next_run_and_a_wrong_clock_does_not_hold_it(store, settings):
    watch_id = scout(store, settings, terms=replace(TERMS, cadence_days=1, budget_eur=0.5))
    watch.change(store, settings, watch_id, cadence_days=30)
    assert row(store, watch_id)["next_due_at"] == (NOW + timedelta(days=30)).isoformat()

    store.write("UPDATE watches SET next_due_at=?", ((NOW + timedelta(days=4000)).isoformat(),))     # written in 2040
    watch.reconcile(store, NOW)
    assert row(store, watch_id)["next_due_at"] == (NOW + timedelta(days=30)).isoformat()


def beside(settings, monkeypatch, watch_id: str, first, second) -> None:
    """``first``, and ``second`` from another connection as soon as the first has read the scout: a request beside a tick."""
    real, others = watch._get, []

    def read(own, asked):
        found = real(own, asked)
        if not others:
            def other() -> None:
                theirs = Store(settings.db_path)
                second(theirs)
                theirs.close()

            others.append(threading.Thread(target=other))
            others[0].start()
            others[0].join(0.3)
        return found

    monkeypatch.setattr(watch, "_get", read)
    first()
    others[0].join(30)
    monkeypatch.setattr(watch, "_get", real)


def test_two_requests_at_once_do_not_write_over_each_other(store, settings, monkeypatch):
    watch_id = scout(store, settings)
    starter, now = Starter(store), NOW + WEEK
    beside(settings, monkeypatch, watch_id, lambda: watch.change(store, settings, watch_id, max_minutes=9.0),
           lambda theirs: watch.pause(theirs, watch_id))
    assert (row(store, watch_id)["state"], row(store, watch_id)["max_minutes"]) == ("paused", 9.0)

    beside(settings, monkeypatch, watch_id, lambda: watch.resume(store, watch_id, NOW),
           lambda theirs: watch.change(theirs, settings, watch_id, budget_eur=9.0))
    assert row(store, watch_id)["state"] == "needs_approval", "a raised ceiling is not resumed past its approval"
    watch.approve(store, settings, watch_id, confirm=True, now=NOW)

    beside(settings, monkeypatch, watch_id, lambda: watch.run_now(store, watch_id, now),
           lambda theirs: tick(theirs, settings, starter, now))
    assert len(starter.calls) == 1 and row(store, watch_id)["next_due_at"] == (now + WEEK).isoformat(), "one run, not two"


def test_pause_resume_run_now_and_remove(store, settings):
    watch_id = scout(store, settings)
    starter = Starter(store)
    watch.pause(store, watch_id)
    assert tick(store, settings, starter, NOW + WEEK) == []
    refused("not_active", lambda: watch.run_now(store, watch_id, NOW))
    watch.resume(store, watch_id, NOW + 2 * WEEK)
    refused("not_paused", lambda: watch.resume(store, watch_id, NOW))
    watch.run_now(store, watch_id, NOW + 2 * WEEK)
    assert tick(store, settings, starter, NOW + 2 * WEEK) == ["started"]
    refused("running", lambda: watch.run_now(store, watch_id, NOW + 2 * WEEK))
    assert watch.remove(store, watch_id) == "000000000001"
    refused("not_found", lambda: watch.pause(store, watch_id))
    starter.end("000000000001", cost=0.4)
    assert watch.listing(store, settings, NOW + 2 * WEEK)["month_spent_eur"] == 0.4, "what it spent stays counted"


def test_memory_switched_off_or_a_recruiting_profile_pauses_it(store, settings):
    watch_id = scout(store, settings)
    starter = Starter(store)
    assert tick(store, replace(settings, memory=False), starter, NOW + WEEK) == ["paused"]
    assert row(store, watch_id)["reason"] == "memory_off"
    watch.resume(store, watch_id, NOW + WEEK)
    save_profile(settings, {"brief": "Find candidates to hire for our sales team"})
    assert tick(store, settings, starter, NOW + WEEK) == ["paused"] and starter.calls == []
    assert row(store, watch_id)["reason"] == "acceptable_use"


def test_a_scout_that_asks_for_people_to_hire_by_job_title_is_paused(store, settings):
    """The brief was checked before each search, the job titles saved with the scout were not."""
    watch_id = scout(store, settings, options=RunOptions(persona_titles=["Procurement Manager", "Job seekers"]))
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["paused"] and starter.calls == []
    assert row(store, watch_id)["reason"] == "acceptable_use"


# ── what a run is given ──────────────────────────────────────────────────────


def test_saved_defaults_fill_only_what_was_not_said():
    profile = {"n_leads": 7, "geographies": ["Sweden"], "exclusions": ["Acme"], "brief": "industry"}
    merged = with_saved_defaults(profile, RunOptions(exclusions=[], brief="", budget_eur=2.0))
    assert (merged.n_leads, merged.geographies, merged.exclusions, merged.brief, merged.budget_eur) == \
        (7, ["Sweden"], [], "", 2.0)
    assert with_saved_defaults({"n_leads": "many"}, RunOptions(n_leads=3)).n_leads == 3


def test_a_run_gets_the_saved_profile_the_lists_as_they_are_now_and_no_review_pause(store, settings):
    save_profile(settings, {"geographies": ["Norway"], "review": True})
    targets = store.add_document(name="targets.csv", kind="targets", doc_type="csv", sha256="0" * 64,
                                 text="hallsta-verkstad.example\nvarmland-stal.example")
    merged = RunOptions(n_leads=4, target_list=["typed.example", "hallsta-verkstad.example", "varmland-stal.example"],
                        geographies=["Norway"], review=True, include_seen=True)    # the start route merged the profile
    watch_id = scout(store, settings, options=merged, extras={"document_ids": [targets["id"], "gone"]})
    kept = json.loads(row(store, watch_id)["options_json"])
    assert (kept["n_leads"], kept["geographies"], kept["target_list"]) == (4, ["Norway"], ["typed.example"])
    assert not set(kept) & set(watch._OWN)

    starter = Starter(store)
    tick(store, settings, starter, NOW + WEEK)
    _run_id, website, options, extras = starter.calls[0]
    assert website == SITE_URL and options.geographies == ["Norway"] and options.n_leads == 4
    assert options.target_list == ["typed.example", "hallsta-verkstad.example", "varmland-stal.example"]
    assert (options.review, options.thorough, options.include_seen) == (False, False, False)
    assert (options.budget_eur, options.max_minutes) == (2.0, 10.0)
    assert extras == {"watch_id": watch_id, "document_ids": [targets["id"]], "strategy": "off", "refresh": False}
    starter.end("000000000001")

    store.delete_document(targets["id"])
    assert store.latest_seller_model(status="approved"), "the model was not read from a list of targets"
    tick(store, settings, starter, NOW + 2 * WEEK)
    assert starter.calls[1][2].target_list == ["typed.example"], "a deleted list takes its names with it"


def test_what_an_earlier_run_turned_away_is_not_taken_up_again_for_ninety_days(store, settings):
    turned = ({"company_name": "Nordic Consult", "domain": "consult.example", "reason_code": "failed_hard_criterion"},
              {"company_name": "Queued AB", "domain": "queued.example", "reason_code": "not_attempted"})
    watch_id = scout(store, settings, rejected=turned)
    now = datetime.now(timezone.utc)
    assert watch._turned_away(store, watch_id, now) == {"consult.example": "Nordic Consult"}
    assert watch._turned_away(store, watch_id, now + timedelta(days=91)) == {}

    known = watch.known_companies(store, settings, RunOptions(), "nordlys.example", watch_id)
    assert "consult.example" in known and "queued.example" not in known
    assert [(r.domain, r.stage, r.reason_code) for r in known.skipped()] == [("consult.example", "standing",
                                                                               "not_attempted")]
    assert "consult.example" not in watch.known_companies(store, settings, RunOptions(), "nordlys.example", "")


# ── a scout repeats the approved search ──────────────────────────────────────


PLAYBOOK = {"mode": "full", "segments": [{"id": "S1", "name": "Manufacturers"}]}


def turned_away(domain: str, **more) -> dict:
    return {"company_name": domain.split(".")[0].title(), "domain": domain, "reason_code": "failed_hard_criterion",
            **more}


def held(store: Store, settings, watch_id: str, domain: str) -> bool:
    return domain in watch.known_companies(store, settings, RunOptions(), "nordlys.example", watch_id)


def test_a_version_approved_for_a_website_with_a_path_makes_its_scout_wait(store, settings):
    """The engine files and finds approvals by ``seller_key`` (host and path), so a scout must as well."""
    url = "https://nordlys.example/about"
    watch_id = scout(store, settings, website=url)
    filed = store.latest_seller_model(status="approved", site=seller_key(url))
    assert filed and row(store, watch_id)["model_id"] == filed["id"]

    store.save_seller_model("k", {**product_model("Something else").model_dump(), "seller_site": seller_key(url)},
                            status="approved")
    assert tick(store, settings, Starter(store), NOW + WEEK) == ["needs_approval"]


def test_a_website_with_a_path_is_not_read_into_a_new_model_unattended(settings, monkeypatch):
    async def go():
        _control, workspaces = open_tenancy(settings, Hosting())
        runs, store = Runs(workspaces, settings, Hosting()), workspaces.store_for(LOCAL)

        async def finish(run_id: str) -> dict:
            await runs.wait(run_id)
            await asyncio.sleep(0)
            return {**store.get_run(run_id), "events": store.events_after(run_id, 0)}

        first = await finish(runs.start(LOCAL, "https://nordlys.example/about", RunOptions(n_leads=1),
                                        extras={"document_ids": [], "strategy": "off"}))
        watch.create(store, settings, first["id"], watch.default_terms(store, settings, first), confirm=True, now=NOW)
        monkeypatch.setattr(understand, "_content_key", lambda *_args: "the site reads differently")
        [ticked] = watch.run_due(store, settings, watch.starter(runs), now=NOW + timedelta(days=8))
        second = await finish(ticked.run_id)
        await runs.shutdown()
        return second

    second = asyncio.run(go())
    assert second["status"] == "done", second["error"]
    assert "product.model" not in {c["seam"] for c in second["result"]["costs"]}
    assert any("changed since you approved the Product Model" in e["message"] for e in second["events"])


def test_what_only_narrows_is_read_as_it_stands_at_each_scheduled_run(store, settings):
    def upload(kind: str, text: str, sha: str) -> str:
        return store.add_document(name=f"{kind}.csv", kind=kind, doc_type="csv", sha256=sha * 64, text=text)["id"]

    save_profile(settings, {"exclusions": ["old-customer.example"]})
    old = upload("exclusions", "do-not-contact.example", "0")
    ran = RunOptions(exclusions=["old-customer.example", "do-not-contact.example"])
    scout(store, settings, options=ran, extras={"document_ids": [old]})

    store.delete_document(old)                      # a list is replaced by deleting it and uploading the new one
    new = upload("exclusions", "do-not-contact.example\nnew-deal.example", "1")
    customers = upload("customers", "buyer.example", "2")
    upload("targets", "wanted.example", "3")        # a list that widens the search is not taken up
    save_profile(settings, {"exclusions": ["old-customer.example", "new-customer.example"]})
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]

    _run_id, _website, options, extras = starter.calls[0]
    assert sorted(options.exclusions) == ["do-not-contact.example", "new-customer.example", "new-deal.example",
                                          "old-customer.example"]
    assert options.target_list == []
    assert sorted(extras["document_ids"]) == sorted([new, customers])


def test_a_field_left_empty_for_the_run_stays_empty_in_its_scheduled_runs(store, settings):
    save_profile(settings, {"geographies": ["Norway"], "disqualifiers": ["consultancies"], "brief": "shipowners"})
    scout(store, settings, options=RunOptions(geographies=[], disqualifiers=[], brief=""))   # emptied for this run
    save_profile(settings, {"geographies": ["Norway"], "disqualifiers": ["consultancies"], "brief": "shipowners",
                            "n_leads": 30, "persona_titles": ["CFO"]})          # saved after the approval
    starter = Starter(store)
    tick(store, settings, starter, NOW + WEEK)
    got = starter.calls[0][2]
    assert (got.geographies, got.disqualifiers, got.brief, got.n_leads, got.persona_titles) == ([], [], "", None, [])


def test_a_search_made_without_a_playbook_is_repeated_without_one(store, settings):
    store.save_strategy("k", {**PLAYBOOK, "seller_site": "nordlys.example"}, status="approved")
    watch_id = scout(store, settings)               # the run it keeps searched with none
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]
    starter.end("000000000001")

    store.save_strategy("k2", {**PLAYBOOK, "seller_site": "nordlys.example"}, status="approved")
    assert tick(store, settings, starter, NOW + 2 * WEEK) == ["started"], "a playbook it does not use is no change"
    starter.end("000000000002")
    watch.change(store, settings, watch_id, budget_eur=3.0)
    watch.approve(store, settings, watch_id, confirm=True, now=NOW + 2 * WEEK)
    assert tick(store, settings, starter, NOW + 3 * WEEK) == ["started"]
    starter.end("000000000003")
    assert [call[3]["strategy"] for call in starter.calls] == ["off", "off", "off"]

    watch.remove(store, watch_id)
    scout(store, settings, "b" * 12, playbook=PLAYBOOK)         # one that did search with a playbook keeps it
    tick(store, settings, starter, NOW + 5 * WEEK)
    assert starter.calls[3][3]["strategy"] == "auto"


def test_run_now_that_starts_nothing_leaves_the_schedule_alone(serve, settings):
    client = serve()
    run_id = _finished(client)
    post = lambda url, body=None: client.post(url, json=body or {}, headers=CSRF)
    watch_id = post("/api/watches", {"run_id": run_id, "confirm": True, "budget_eur": 2,
                                     "month_cap_eur": 2}).json()["id"]
    due = lambda: client.get("/api/watches").json()["watches"][0]["next_due_at"]
    was, store = due(), Store(settings.db_path)

    store.create_run("c" * 12, SITE_URL, {})         # another run of this workspace is going
    store.update_run("c" * 12, status="running")
    held_lock = claim_run(store.path.parent, "c" * 12)
    assert post(f"/api/watches/{watch_id}/run").json()["outcome"] == "busy"
    assert due() == was, "nothing was started, and nothing is to start at the next tick either"
    release_run(store.path.parent, "c" * 12, held_lock)
    store.update_run("c" * 12, status="done")

    store.write("INSERT INTO watch_runs(watch_id,scheduled_at,run_id,month,reserved_eur,settled,outcome,cost_eur) "
                "VALUES(?,'2000-01-01T00:00:00+00:00','',?,0,1,'done',2.0)",
                (watch_id, datetime.now(timezone.utc).strftime("%Y-%m")))       # the month's cap is used up
    assert post(f"/api/watches/{watch_id}/run").json()["outcome"] == "month_cap"
    assert due() == was


# ── what a later run of a scout takes up again ───────────────────────────────


def test_what_a_run_that_stopped_before_delivering_found_is_not_found_as_new(store, settings):
    watch_id = scout(store, settings)
    starter = Starter(store)
    tick(store, settings, starter, NOW + WEEK)
    starter.end("000000000001", "failed")
    store.update_run("000000000001", result_json={
        "leads": [{"company": {"domain": "glas.example", "name": "Gotland Glas"}}], "rejected": []})

    known = watch.known_companies(store, settings, RunOptions(), "nordlys.example", watch_id)
    assert "glas.example" in known
    assert [(r.company_name, r.domain, r.stage, r.reason_code) for r in known.skipped()] == [
        ("Gotland Glas", "glas.example", "standing", "already_delivered")]


def test_a_company_a_rule_turned_away_is_read_again_once_the_rule_is_off(store, settings):
    """A rule's verdict is the rule's, not the company's: one still on turns the company away again by itself."""
    watch_id = scout(store, settings, rejected=(
        turned_away("big.example", stage="rule", reason="Is NOT this kind of company: a company with 250 or more "
                                                        "employees. Skipped because of your rule."),
        turned_away("consult.example")))
    assert not held(store, settings, watch_id, "big.example")
    assert held(store, settings, watch_id, "consult.example")


def test_what_a_continuation_of_a_scouts_run_turned_away_is_held_as_well(store, settings):
    watch_id = scout(store, settings)
    starter = Starter(store)
    tick(store, settings, starter, NOW + WEEK)
    starter.end("000000000001", "failed", leads=0)

    def continued(old: str, new: str, domain: str, status: str = "done") -> None:
        store.create_run(new, SITE_URL, RunOptions().model_dump())
        continuation.carry(store, old, new)
        store.update_run(new, status=status, result_json={"leads": [], "rejected": [turned_away(domain)]})

    continued("000000000001", "c" * 12, "second.example", "failed")     # the scout's run, continued twice
    continued("c" * 12, "d" * 12, "third.example")
    continued("a1b2c3d4e5f6", "e" * 12, "source.example")               # and the run it was made from
    for domain in ("second.example", "third.example", "source.example"):
        assert held(store, settings, watch_id, domain), domain


def test_newly_approved_versions_forget_what_was_turned_away_under_the_old_ones(store, settings):
    watch_id = scout(store, settings, rejected=(turned_away("rederi.example"),))
    watch.change(store, settings, watch_id, budget_eur=3.0)
    watch.approve(store, settings, watch_id, confirm=True, now=NOW)
    assert held(store, settings, watch_id, "rederi.example"), "a raised ceiling changes no criterion"

    store.save_seller_model("k", {**product_model("Also sells outside Sweden").model_dump(),
                                  "seller_site": "nordlys.example"}, status="approved")
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["needs_approval"]
    watch.approve(store, settings, watch_id, confirm=True, now=NOW + WEEK)
    assert not held(store, settings, watch_id, "rederi.example")

    # a continuation of that older run searches with its old model, so what it says is as old
    store.create_run("c" * 12, SITE_URL, RunOptions().model_dump())
    continuation.carry(store, "a1b2c3d4e5f6", "c" * 12)
    store.update_run("c" * 12, status="done", result_json={"leads": [], "rejected": [turned_away("later.example")]})
    assert not held(store, settings, watch_id, "later.example")

    assert tick(store, settings, starter, NOW + WEEK) == ["started"]     # and what the new versions turn away is held
    starter.end("000000000001")
    store.update_run("000000000001", result_json={"leads": [], "rejected": [turned_away("new.example")]})
    assert held(store, settings, watch_id, "new.example")


# ── the workspace's own records ──────────────────────────────────────────────


def test_each_workspace_sees_only_its_own_scouts(store, settings, tmp_path):
    watch_id = scout(store, settings)
    other = Store(tmp_path / "other" / "phiuto.sqlite3")
    assert watch.listing(other, settings, NOW)["watches"] == []
    refused("not_found", lambda: watch.pause(other, watch_id))
    refused("not_found", lambda: watch.create(other, settings, "a1b2c3d4e5f6", TERMS, confirm=True, now=NOW))
    starter = Starter(other)
    assert watch.run_due(other, settings, starter, now=NOW + WEEK) == [] and starter.calls == []


def test_scouts_are_exported_kept_by_the_sweep_and_an_erased_name_leaves_their_options(store, settings):
    watch_id = scout(store, settings, options=RunOptions(brief="Ask for Karin Lindqvist-Testperson at Hallsta"))
    tick(store, settings, Starter(store), NOW + WEEK)
    exported = store.export_all()
    assert [w["id"] for w in exported["watches"]] == [watch_id] and len(exported["watch_runs"]) == 1
    store.sweep(payload_days=14, result_days=180, now=NOW + timedelta(days=500))
    assert len(store.export_all()["watches"]) == 1 and store.export_all()["watch_runs"] == []
    store.erase_person("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
    assert "Lindqvist" not in row(store, watch_id)["options_json"]


NAMED = "Karin Lindqvist"


def test_an_erasure_reaches_a_sole_trader_listed_by_their_own_domain(store, settings):
    watch_id = scout(store, settings, options=RunOptions(target_list=["https://karin-lindqvist.example/", "acme.example"],
                                                         exclusions=["Acme", f"{NAMED} Konsult"]))
    store.erase_person(NAMED, "karin-lindqvist.example")
    stored = row(store, watch_id)["options_json"]
    assert "indqvist" not in stored and json.loads(stored)["target_list"] == ["acme.example"]
    assert json.loads(stored)["exclusions"][0] == "Acme"


def test_a_list_entry_an_erasure_changes_is_dropped_from_a_scout(store, settings):
    """What would be left of "[erased on request] Bygg" names no company, and a tick would search for it."""
    named = "Ragnhild Provsson"
    watch_id = scout(store, settings, options=RunOptions(
        target_list=[f"{named} Bygg", "acme.example"], exclusions=[f"{named} Bygg"],
        competitors=[f"{named} Konsult", "Other AB"], persona_titles=[f"assistant to {named}"],
        brief=f"Ask for {named}"))
    store.erase_person(named, "rpbygg.example")
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]
    got = starter.calls[0][2]
    assert (got.target_list, got.exclusions, got.competitors, got.persona_titles) == (
        ["acme.example"], [], ["Other AB"], [])
    assert "Provsson" not in got.brief and "Provsson" not in row(store, watch_id)["options_json"]


def test_an_erasure_reaches_a_sole_trader_whose_site_is_on_a_hosting_platform(store, settings):
    watch_id = scout(store, settings, options=RunOptions(target_list=["https://karin-lindqvist.wixsite.com/hem",
                                                                      "https://acme.wixsite.com/"]))
    store.erase_person(NAMED, "karin-lindqvist.wixsite.com")
    assert json.loads(row(store, watch_id)["options_json"])["target_list"] == ["https://acme.wixsite.com/"]


def test_a_run_is_copied_into_the_approved_versions_as_an_erasure_left_it(store, settings, monkeypatch):
    run_id = finished_run(store)
    store.update_run(run_id, model_json=product_model(f"Software championed by {NAMED}").model_dump())
    real = watch._keepable

    def erased_after_the_first_read(*args):
        monkeypatch.setattr(watch, "_keepable", real)
        run = real(*args)
        store.erase_person(NAMED, "hallsta-verkstad.example")
        return run

    monkeypatch.setattr(watch, "_keepable", erased_after_the_first_read)
    watch.create(store, settings, run_id, TERMS, confirm=True, now=NOW)
    approved = store.latest_seller_model(status="approved")
    assert approved and "Lindqvist" not in json.dumps(approved)


def test_keeping_a_run_between_two_steps_of_an_erasure_leaves_no_copy_of_the_name(store, settings, monkeypatch):
    run_id = finished_run(store)
    store.update_run(run_id, model_json=product_model(f"Software championed by {NAMED}").model_dump())
    real = store._erase_from_sources

    def kept_scouting_midway(target):
        # the stored versions have been rewritten by now and the runs have not: the copy comes from the old run
        watch.create(store, settings, run_id, TERMS, confirm=True, now=NOW)
        return real(target)

    monkeypatch.setattr(store, "_erase_from_sources", kept_scouting_midway)
    store.erase_person(NAMED, "hallsta-verkstad.example")
    approved = store.latest_seller_model(status="approved")
    assert approved and "Lindqvist" not in json.dumps(approved)


def test_what_a_run_is_started_with_is_read_after_the_reservation_not_before(store, settings, monkeypatch):
    scout(store, settings, options=RunOptions(brief=f"Ask for {NAMED}"))
    real = watch._reserve

    def erased_while_waiting_for_the_write_lock(*args):
        store.erase_person(NAMED, "hallsta-verkstad.example")
        return real(*args)

    monkeypatch.setattr(watch, "_reserve", erased_while_waiting_for_the_write_lock)
    starter = Starter(store)
    assert tick(store, settings, starter, NOW + WEEK) == ["started"]
    assert "Lindqvist" not in starter.calls[0][2].brief


def test_a_turned_away_name_an_erasure_took_out_does_not_come_back(store, settings):
    turned = ({"company_name": f"{NAMED} Konsult", "domain": "konsult.example",
               "reason_code": "failed_hard_criterion"},)
    watch_id = scout(store, settings, rejected=turned)
    known = watch.known_companies(store, settings, RunOptions(), "nordlys.example", watch_id)
    assert "konsult.example" in known                        # the run has taken it up, name and all
    store.erase_person(NAMED, "konsult.example")             # while the run is still going
    skipped = known.skipped()
    assert [r.domain for r in skipped] == ["konsult.example"]
    assert "Lindqvist" not in json.dumps([r.model_dump() for r in skipped])


def test_the_environment_sets_the_scheduler_and_its_ceiling_within_bounds(monkeypatch, tmp_path):
    env = {"PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_SCHEDULER": "1", "PHIUTO_UNATTENDED_MONTH_EUR": "5000",
           "PHIUTO_WATCH_MAX": "2"}
    monkeypatch.setattr(config, "load_env", lambda: dict(env))
    got = config.get_settings()
    assert (got.scheduler, got.unattended_month_eur, got.watch_max) == (True, 1000.0, 2)
    assert [c.name for c in _optional(got) if c.name == "Standing scouts"]
    assert not [c for c in _optional(replace(got, scheduler=False)) if c.name == "Standing scouts"]


@pytest.mark.parametrize("raw", ["5,0", "0,0", "-1", "nan", "inf", "five"])
def test_an_unattended_ceiling_that_cannot_be_read_stops_the_start_rather_than_meaning_20(monkeypatch, tmp_path, raw):
    env = {"PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_UNATTENDED_MONTH_EUR": raw}
    monkeypatch.setattr(config, "load_env", lambda: dict(env))
    with pytest.raises(config.SettingsError, match="PHIUTO_UNATTENDED_MONTH_EUR .*nothing runs unattended"):
        config.get_settings()


@pytest.mark.parametrize(("raw", "read"), [("", 20.0), ("0", 0.0), (" 7.5 ", 7.5)])
def test_an_unattended_ceiling_is_20_when_unset_and_0_allows_nothing(monkeypatch, tmp_path, raw, read):
    env = {"PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_UNATTENDED_MONTH_EUR": raw}
    monkeypatch.setattr(config, "load_env", lambda: dict(env))
    assert config.get_settings().unattended_month_eur == read


# ── the real engine ──────────────────────────────────────────────────────────


def test_a_standing_run_delivers_only_new_companies_and_nothing_new_pays_for_no_assessment(settings, monkeypatch):
    studied: list[str] = []
    for name in ("_study", "_start_market"):            # what a run buys beside its search for companies
        real = getattr(Engine, name)
        monkeypatch.setattr(Engine, name, staticmethod(
            lambda ctx, *args, real=real, name=name: studied.append(f"{name} {ctx.run_id}") or real(ctx, *args)))

    async def go():
        _control, workspaces = open_tenancy(settings, Hosting())
        runs, store = Runs(workspaces, settings, Hosting()), workspaces.store_for(LOCAL)

        async def finish(run_id: str) -> dict:
            await runs.wait(run_id)
            await asyncio.sleep(0)                       # the claim is released by the task's done callback
            run = store.get_run(run_id)
            assert run["status"] == "done", run["error"]
            return {**run, "events": store.events_after(run_id, 0)}

        first = await finish(runs.start(LOCAL, SITE, RunOptions(n_leads=4)))
        watch_id = watch.create(store, settings, first["id"], watch.default_terms(store, settings, first), confirm=True,
                                now=NOW)
        later = []
        for week in (1, 2):
            [ticked] = watch.run_due(store, settings, watch.starter(runs), now=NOW + week * timedelta(days=8))
            assert ticked.outcome == "started"
            later.append(await finish(ticked.run_id))
        spent = slots(store)
        view = watch.listing(store, settings, NOW + 2 * timedelta(days=8))
        await runs.shutdown()
        return first, later, spent, view, watch_id

    first, (second, third), spent, view, watch_id = asyncio.run(go())
    domains = lambda run: {lead["company"]["domain"] for lead in run["result"]["leads"]}
    assert domains(first) and domains(second) and not domains(second) & domains(first)
    assert not domains(third)
    assert second["extras"]["watch_id"] == watch_id and second["options"]["review"] is False
    assert any(e["message"].startswith("Standing scout") for e in second["events"])
    # "Run now" comes this way too, so the line claims no schedule
    assert not any("on its schedule" in e["message"] for e in second["events"])
    assert not any(e["message"].startswith("Standing scout") for e in first["events"])
    assert not any("changed since you approved" in e["message"] for e in second["events"])

    turned = {r["domain"] for r in first["result"]["rejected"] if r["reason_code"] == "failed_hard_criterion"}
    again = [r for r in second["result"]["rejected"] + third["result"]["rejected"] if r["domain"] in turned]
    assert turned and all(r["stage"] == "standing" for r in again), again

    gap = third["result"]["gap_report"]
    assert gap["termination"] == "diminishing_returns" and gap["narrative"].startswith("Nothing new")
    assert gap["next_steps"] == []
    assert {c["seam"] for c in third["result"]["costs"]} == {"seed.search", "replan.angles"}, "nobody assessed or studied"
    assert "company.assess" in {c["seam"] for c in first["result"]["costs"]}
    assert not studied, "neither a scout's run nor the run it came from buys a market study: no screen of theirs shows one"
    assert second["result"]["gap_report"]["skipped_known"] == sum(
        r["stage"] == "memory" for r in second["result"]["rejected"])

    assert [s["outcome"] for s in spent] == ["done", "nothing_new"]
    assert [s["cost_eur"] for s in spent] == [second["result"]["total_cost_eur"], third["result"]["total_cost_eur"]]
    assert view["watches"][0]["last_new_count"] == 0 and view["watches"][0]["failures"] == 0


def test_a_scout_whose_first_search_finds_only_what_it_knows_looks_in_the_replanned_places(settings, monkeypatch):
    """It asks the same first questions every week. Stopping when they came up empty made every scout report "nothing new"
    from its second month on, while the same search started by hand went on and found companies."""
    batches = json.loads((Path(__file__).parent / "fixtures" / "llm" / "candidates.json").read_text(encoding="utf-8"))
    waves: dict[str, list[int]] = {}
    later: list = []
    real_wave, real_search = Discovery.wave, OfflineLLM.search

    async def wave(disc, n, *args, **kwargs):
        waves.setdefault(disc.ctx.run_id, []).append(n)
        return await real_wave(disc, n, *args, **kwargs)

    async def search(llm, seam, system, user, schema, *, options=None):
        if seam != "seed.search":
            return await real_search(llm, seam, system, user, schema, options=options)
        llm.meter.add(seam, "gpt-5.6", 1000, 400, searches=2)
        return schema.model_validate({"candidates": batches[0] if waves[next(reversed(waves))][-1] <= 1 else later}), []

    monkeypatch.setattr(Discovery, "wave", wave)
    monkeypatch.setattr(OfflineLLM, "search", search)

    async def go():
        _control, workspaces = open_tenancy(settings, Hosting())
        runs, store = Runs(workspaces, settings, Hosting()), workspaces.store_for(LOCAL)

        async def finish(run_id: str) -> dict:
            await runs.wait(run_id)
            await asyncio.sleep(0)
            return store.get_run(run_id)

        first = await finish(runs.start(LOCAL, SITE, RunOptions(n_leads=8),
                                        extras={"document_ids": [], "strategy": "off"}))
        watch.create(store, settings, first["id"], watch.default_terms(store, settings, first), confirm=True, now=NOW)
        out = []
        for week, there in ((1, batches[2]), (2, [])):
            later[:] = there
            [ticked] = watch.run_due(store, settings, watch.starter(runs), now=NOW + week * timedelta(days=8))
            out.append(await finish(ticked.run_id))
        ended = [s["outcome"] for s in slots(store)]
        await runs.shutdown()
        return first, out, ended

    first, (second, third), ended = asyncio.run(go())
    domains = lambda run: {lead["company"]["domain"] for lead in run["result"]["leads"]}
    assert domains(second) and not domains(second) & domains(first)
    assert max(waves[second["id"]]) >= 2 and max(waves[third["id"]]) >= 2
    assert ended == ["done", "nothing_new"] and not domains(third)
    assert third["result"]["gap_report"]["narrative"].startswith("Nothing new")


def test_a_model_approved_without_a_content_key_is_not_called_changed(settings):
    async def go():
        _control, workspaces = open_tenancy(settings, Hosting())
        runs, store = Runs(workspaces, settings, Hosting()), workspaces.store_for(LOCAL)
        store.save_seller_model("", {**product_model().model_dump(), "seller_site": "nordlys.example"},
                                status="approved")
        run_id = runs.start(LOCAL, SITE, RunOptions(n_leads=1), extras={"document_ids": [], "strategy": "off"})
        await runs.wait(run_id)
        events = [e["message"] for e in store.events_after(run_id, 0)]
        await runs.shutdown()
        return events

    events = asyncio.run(go())
    assert any("is used as you left it" in m for m in events)
    assert not any("changed since you approved" in m for m in events)


# ── the server ───────────────────────────────────────────────────────────────


def _finished(client) -> str:
    started = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 2}}, headers=CSRF)
    assert started.status_code == 200, started.text
    await_status(client, started.json()["run_id"], "done")
    return started.json()["run_id"]


def test_the_local_routes_create_change_run_and_delete_a_scout(serve):
    client = serve()
    run_id = _finished(client)
    post = lambda url, body=None: client.post(url, json=body or {}, headers=CSRF)

    asked = post("/api/watches", {"run_id": run_id})
    assert asked.status_code == 409 and asked.json()["code"] == "confirm_needed"
    assert "€4.00" in asked.json()["detail"] and client.get("/api/watches").json()["watches"] == []
    made = post("/api/watches", {"run_id": run_id, "confirm": True, "budget_eur": 2, "month_cap_eur": 9})
    assert made.status_code == 201, made.text
    watch_id = made.json()["id"]
    view = client.get("/api/watches").json()
    assert view["month_ceiling_eur"] == 20.0 and view["watches"][0]["month_cap_eur"] == 9.0

    assert post("/api/watches", {"run_id": "nothing", "confirm": True}).status_code == 404
    bad = client.patch(f"/api/watches/{watch_id}", json={"cadence_days": 2}, headers=CSRF)
    assert bad.status_code == 422 and bad.json()["code"] == "bad_terms"
    assert post(f"/api/watches/{watch_id}/pause").json()["watches"][0]["state"] == "paused"
    assert post(f"/api/watches/{watch_id}/run").json()["code"] == "not_active"
    assert post(f"/api/watches/{watch_id}/resume").json()["watches"][0]["state"] == "active"
    raised = client.patch(f"/api/watches/{watch_id}", json={"budget_eur": 3}, headers=CSRF).json()
    assert raised["watches"][0]["state"] == "needs_approval"
    assert post(f"/api/watches/{watch_id}/approve").json()["code"] == "confirm_needed"
    assert post(f"/api/watches/{watch_id}/approve", {"confirm": True}).json()["watches"][0]["state"] == "active"

    ran = post(f"/api/watches/{watch_id}/run").json()
    assert ran["outcome"] == "started", ran
    await_status(client, ran["run_id"], "done")
    listed = {r["id"]: r.get("standing", False) for r in client.get("/api/runs").json()}
    assert listed == {run_id: False, ran["run_id"]: True}
    wait_until(lambda: client.get("/api/watches").json()["watches"][0]["last_run_id"] == ran["run_id"])

    assert client.delete(f"/api/watches/{watch_id}", headers=CSRF).json() == {"ok": True}
    assert client.get("/api/watches").json()["watches"] == []
    assert post(f"/api/watches/{watch_id}/pause").status_code == 404


def test_the_server_merges_the_saved_profile_into_a_started_run(serve, settings):
    client = serve()
    save_profile(settings, {"geographies": ["Sweden"], "exclusions": ["Acme"]})
    started = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 1, "exclusions": []}},
                          headers=CSRF)
    options = client.get(f"/api/runs/{started.json()['run_id']}").json()["options"]
    assert options["geographies"] == ["Sweden"] and options["exclusions"] == []

    save_profile(settings, {"brief": "Find candidates to hire for our sales team"})
    refusal = client.post("/api/runs", json={"website": SITE}, headers=CSRF)
    assert refusal.status_code == 400 and refusal.json()["code"] == "acceptable_use"


def test_hosted_and_public_refuse_the_routes_and_the_scheduler(serve, settings):
    client = serve(hosted_config())
    tenant = join(client, "karin@nordlys.example")
    for answered in (tenant.get("/api/watches"), tenant.post("/api/watches", json={"run_id": "a", "confirm": True})):
        assert answered.status_code == 404 and answered.json()["code"] == "not_found"

    base = {"PHIUTO_SECRET": service_secret(), "PHIUTO_PUBLIC_URL": "https://app.phiuto.example",
            "PHIUTO_SCHEDULER": "1"}
    for mode in ("hosted", "public"):
        with pytest.raises(HostingConfigError) as caught:
            load_hosting({**base, "PHIUTO_MODE": mode})
        assert "PHIUTO_SCHEDULER must NOT be set" in str(caught.value)
    assert load_hosting({"PHIUTO_SCHEDULER": "1"}).mode == "local"


def test_the_server_clears_stale_claims_at_boot_and_ticks_only_when_asked(serve, settings):
    seeded = Store(settings.db_path)
    watch_id = scout(seeded, settings)
    later = NOW + WEEK

    with pytest.raises(KeyboardInterrupt):
        watch.run_due(seeded, settings, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt), now=later)
    client = serve(clock=lambda: later + timedelta(hours=1))
    assert slots(seeded)[0]["outcome"] == "abandoned" and row(seeded, watch_id)["running_run_id"] == ""
    assert client.get("/api/runs").json()[0]["id"] == "a1b2c3d4e5f6", "nothing was started"
    assert len(client.get("/api/runs").json()) == 1

    ticking = serve(settings_=replace(settings, scheduler=True), clock=lambda: NOW + 2 * WEEK)
    wait_until(lambda: len(ticking.get("/api/runs").json()) == 2)
    started = ticking.get("/api/runs").json()
    assert [r.get("standing", False) for r in started] in ([True, False], [False, True])
    wait_until(lambda: row(seeded, watch_id)["last_run_id"] != "")


# ── the command line ─────────────────────────────────────────────────────────


@pytest.fixture
def shell(monkeypatch, tmp_path, capsys):
    """``main(argv)`` in a local, offline environment and nothing from the developer's own."""
    env = {"PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_OFFLINE": "1"}
    monkeypatch.setattr(config, "load_env", lambda: dict(env))
    monkeypatch.setattr(hosting_module, "load_env", lambda: dict(env))

    def run(*argv: str) -> tuple[int, str, str]:
        code = main(list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err

    run.env = env
    return run


def test_the_command_line_keeps_lists_runs_and_removes_a_scout(shell, settings, store, monkeypatch):
    finished_run(store)
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    code, out, _err = shell("watch", "add", "a1b2c3d4e5f6", "--every", "7", "--budget", "2")
    assert code == 1 and "€2.00" in out and "Nothing was saved" in out and store.rows("SELECT 1 FROM watches") == []
    code, out, _err = shell("watch", "add", "a1b2c3d4e5f6", "--every", "7", "--budget", "2", "--yes")
    assert code == 0 and "Standing scout " in out
    watch_id = store.row("SELECT id FROM watches")["id"]

    assert watch_id in shell("watch", "list")[1]
    assert shell("watch", "run-due")[:2] == (0, "  Nothing is due.\n")
    store.write("UPDATE watches SET next_due_at=?", ("2020-01-01T00:00:00+00:00",))
    store.put_payload("https://old.example/", "https://old.example/", 200, "text/html", "<p>read years ago</p>")
    store.write("UPDATE payloads SET fetched_at='2020-01-01T00:00:00+00:00'")
    code, out, err = shell("watch", "run-due")
    assert code == 0 and f"{watch_id}  started" in out and " new  " in out, out + err
    assert store.get_payload("https://old.example/") is None, "on a timer no server is up to clear the page cache"
    assert slots(store)[0]["settled"] == 1 and row(store, watch_id)["last_new_count"] > 0

    assert shell("watch", "pause", watch_id)[0] == 0 and row(store, watch_id)["state"] == "paused"
    assert shell("watch", "resume", watch_id)[0] == 0 and row(store, watch_id)["state"] == "active"
    assert shell("watch", "set", watch_id, "--budget", "3")[0] == 0
    assert row(store, watch_id)["state"] == "needs_approval"
    assert shell("watch", "approve", watch_id, "--yes")[0] == 0 and row(store, watch_id)["state"] == "active"
    assert shell("watch", "rm", watch_id)[0] == 0
    code, _out, err = shell("watch", "pause", watch_id)
    assert code == 1 and "no such standing scout" in err


def test_the_command_line_refuses_standing_scouts_outside_local_mode(shell):
    shell.env.update(PHIUTO_MODE="hosted", PHIUTO_SECRET=service_secret(),
                     PHIUTO_PUBLIC_URL="https://app.phiuto.example", OPENAI_API_KEY="sk-" + "x" * 40)
    for argv in (("watch", "list"), ("watch", "run-due")):
        code, _out, err = shell(*argv)
        assert code == 2 and "nothing runs unattended" in err


def test_run_at_a_terminal_shows_the_plan_and_asks_before_it_searches(shell, store, monkeypatch):
    asked: list[str] = []
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: asked.append(prompt) or "n")
    code, out, _err = shell("run", SITE, "-n", "2", "--minutes", "9", "--brief", "industry", "--exclude", "Acme")
    assert code == 0 and "Plan:" in out and "Estimated cost" in out and "Nothing was searched" in out
    assert len(asked) == 1
    run = store.get_run(store.list_runs()[0]["id"])
    assert run["status"] == "cancelled" and run["result"] is None
    assert (run["options"]["max_minutes"], run["options"]["brief"], run["options"]["exclusions"]) == \
        (9.0, "industry", ["Acme"])

    asked.clear()
    code, out, _err = shell("run", SITE, "-n", "2", "--plan-only")
    assert code == 0 and "Nothing was searched" in out and asked == []
    code, out, _err = shell("run", SITE, "-n", "2", "--yes")
    assert code == 0 and "watch add" in out and asked == []
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    code, out, _err = shell("run", SITE, "-n", "2")
    assert code == 0 and "watch add" in out and asked == [], "a script runs on as before"
    code, _out, err = shell("run", SITE, "--brief", "Find candidates to hire for our sales team")
    assert code == 2 and err
