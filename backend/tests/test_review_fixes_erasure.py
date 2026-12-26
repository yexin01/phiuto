"""An erasure holds against a run that is still writing: the engine keeps its leads in memory and writes the whole result
again on every snapshot, and its events and provenance rows one by one. Also what an erasure takes out of the other
things a run stores. Every erasure here is the store's own erasure call. The people and companies are invented."""

from __future__ import annotations

import asyncio
import copy
import json
import sqlite3
import threading

import pytest

import phiuto.store as store_module
from phiuto import continuation, marks, memory
from phiuto.engine import Engine
from phiuto.models import Company, GoalSpec, Lead, Plan, RunOptions, short_id
from phiuto.store import Store
from phiuto.tenancy import _fingerprints_for

RUN = "aaaaaaaaaaaa"
KARIN, NILS = "Karin Lindqvist", "Nils Provsson"
TRADER, TRADER_AT = "Karin Lindqvist Bygg", "klbygg.example"            # a sole trader, known by the company name alone
WORKS, WORKS_AT = "Hallsta Verkstad AB", "hallsta-verkstad.example"     # nothing but its pages names anybody


def _page(url: str, quote: str) -> dict:
    return {"url": url, "quote": quote, "grounded": True}


def _lead(domain: str, name: str, *, quote: str = "", why: tuple[str, ...] = ()) -> dict:
    return Lead.model_validate({
        "id": short_id(domain), "status": "company_only", "why": list(why),
        "company": {"id": short_id(domain), "name": name, "domain": domain, "website": f"https://{domain}/",
                    "evidence": [_page(f"https://{domain}/om", quote)] if quote else []}}).model_dump()


def _turned_away(domain: str, name: str, reason: str) -> dict:
    return {"company_name": name, "domain": domain, "reason_code": "failed_hard_criterion", "reason": reason,
            "stage": "qualify", "evidence": [_page(f"https://{domain}/", reason)]}


def _study(*posts: tuple[str, str]) -> dict:
    top = [{"title": title, "url": url, "snippet": title} for title, url in posts]
    return {"reddit": {"study": "reddit", "source": "api", "n_queries": 1, "n_hits": len(top), "themes": [],
                       "top": top}}


def _result() -> dict:
    return {
        "leads": [_lead(TRADER_AT, TRADER, quote="Firman drivs av Karin Lindqvist.", why=(f"{TRADER} växer.",
                                                                                         "Bolaget anställer.")),
                  _lead("acme.example", "Acme AB", quote=f"{KARIN} avböjde.")],          # a namesake elsewhere
        "rejected": [_turned_away(TRADER_AT, TRADER, f"{TRADER} har en anställd."),
                     _turned_away("annan.example", "Annan AB", f"{KARIN} nämns.")],
        "studies": _study((f"{KARIN}: my year as a builder", "https://forum.example/r/x/karin-lindqvist-1a2b"),
                          ("Timber prices", "https://forum.example/r/y")),
    }


def _running(store: Store, result: dict | None = None, run_id: str = RUN) -> None:
    store.create_run(run_id, "https://nordlys.example", {})
    store.update_run(run_id, status="running", result_json=result if result is not None else {"leads": []})


def _stored(store: Store) -> dict:
    return store.get_run(RUN)["result"]


def _said(value: object) -> str:
    return json.dumps(value, ensure_ascii=False).casefold()


def _erased_then_written_again(store: Store, result: dict, domain: str = TRADER_AT) -> tuple[dict, dict]:
    """(what the erasure left, what is stored after the engine's next snapshot of its own older copy)."""
    _running(store, result)
    held = copy.deepcopy(result)
    store.erase_person(KARIN, domain)
    left = _stored(store)
    store.update_run(RUN, result_json=held)
    assert held == result                       # the engine's own copy is not rewritten under it
    return left, _stored(store)


# -- the stored result -------------------------------------------------------------------------------------------------

def test_a_company_named_after_the_erased_person_does_not_come_back(store):
    left, stored = _erased_then_written_again(store, _result())

    lead = stored["leads"][0]
    assert lead["company"]["name"] == "[erased on request] Bygg" and "karin" not in _said(lead)
    assert lead["why"] == ["Bolaget anställer."] and lead == left["leads"][0]


def test_a_rejected_entry_about_such_a_company_does_not_come_back(store):
    left, stored = _erased_then_written_again(store, _result())

    assert stored["rejected"][0]["company_name"] == "[erased on request] Bygg"
    assert "karin" not in _said(stored["rejected"][0]) and stored["rejected"] == left["rejected"]


def test_a_study_post_that_names_the_person_does_not_come_back(store):
    left, stored = _erased_then_written_again(store, _result())

    named, other = stored["studies"]["reddit"]["top"]
    assert named == {"title": "", "url": "", "snippet": ""} and other["title"] == "Timber prices"
    assert stored["studies"] == left["studies"]


def test_the_snapshot_is_stored_as_the_erasure_left_it_and_nobody_elsewhere_is_touched(store):
    result = _result()
    left, stored = _erased_then_written_again(store, result)

    assert stored == left
    assert stored["leads"][1] == result["leads"][1] and stored["rejected"][1] == result["rejected"][1]


@pytest.mark.parametrize("quote", [
    f"Ny vd efter {KARIN}.",
    f"{KARIN}s efterträdare är utsedd.",                    # the genitive
    f"Vår nya vd ({KARIN}) börjar i maj.",
    "Kontakt: Karin  LINDQVIST, hållbarhetschef",
])
def test_a_quote_that_names_the_person_does_not_come_back_though_nothing_else_spells_them(store, quote):
    result = {"leads": [_lead(WORKS_AT, WORKS, quote=quote)]}

    left, stored = _erased_then_written_again(store, result, WORKS_AT)

    assert "karin" not in _said(stored) and stored == left
    assert stored["leads"][0]["company"]["name"] == WORKS


@pytest.mark.parametrize("domain, company, quote", [
    # the name runs on into another word, so only the company's name, or its address, offers it whole
    ("klbygg.example", "Karin Lindqvistbygg AB", "Vi bygger hus."),
    ("karinlindqvist.example", "KL Bygg", "Ansvarig utgivare: Lindqvist, Karin."),
    ("lindqvistkarin.wixsite.com", "KL Bygg", "Ansvarig utgivare: Lindqvist, Karin."),
])
def test_a_companys_name_and_address_are_offered_as_company_memory_offers_them(store, domain, company, quote):
    left, stored = _erased_then_written_again(store, {"leads": [_lead(domain, company, quote=quote)]}, domain)

    assert "karin lindqvist" not in _said(stored) and stored == left


def test_what_the_run_finds_only_after_the_erasure_is_searched_too(store):
    """The erasure found nothing to remove: the company was not in the stored copy yet."""
    _running(store)
    store.erase_person(KARIN, TRADER_AT)

    store.update_run(RUN, result_json=json.dumps(_result()))        # a pre-serialised snapshot too

    stored = _stored(store)
    assert "karin" not in _said([stored["leads"][0], stored["rejected"][0], stored["studies"]])


def test_a_post_is_searched_at_a_company_the_run_has_so_far_only_read_pages_of(store):
    _running(store)
    store.add_source(RUN, "fetch", lane="web_search", url=f"https://{TRADER_AT}/om", outcome="ok")
    store.erase_person(KARIN, TRADER_AT)

    store.update_run(RUN, result_json={"leads": [], "studies": _result()["studies"]})

    assert "karin" not in _said(_stored(store))


def test_an_erasure_under_an_earlier_secret_still_holds_for_a_snapshot(settings):
    first = Store(settings.db_path, pepper="first-secret")
    first.erase_person(KARIN, TRADER_AT)
    first.close()
    rotated = Store(settings.db_path, pepper="second-secret", previous_peppers=("first-secret",))
    _running(rotated, _result())

    assert "karin" not in _said(_stored(rotated)["leads"][0])
    rotated.close()


def test_an_erasure_filed_while_a_snapshot_is_being_checked_still_reaches_it(settings, monkeypatch):
    """The server erases in a thread of its own: between the check of a snapshot and its write is no gap."""
    server, operator = Store(settings.db_path), Store(settings.db_path)
    _running(server)
    real, erasures, failures = store_module._dumps, [], []

    def request() -> None:
        try:
            operator.erase_person(KARIN, TRADER_AT)
        except BaseException as exc:            # a writer that dies is the finding
            failures.append(exc)

    def while_the_checked_snapshot_is_being_written(value):
        if not erasures and isinstance(value, dict) and value.get("leads"):
            erasures.append(threading.Thread(target=request))
            erasures[0].start()
            erasures[0].join(timeout=0.3)
        return real(value)

    monkeypatch.setattr(store_module, "_dumps", while_the_checked_snapshot_is_being_written)
    try:
        server.update_run(RUN, status="done", result_json=_result())
        erasures[0].join(timeout=10)
        assert not erasures[0].is_alive() and failures == []
        assert "karin" not in _said(_stored(server)["leads"][0])
    finally:
        for thread in erasures:
            thread.join(timeout=10)
        server.close()
        operator.close()


# -- the goal, the plan and the options the run was made from ----------------------------------------------------------

def _asked_for() -> dict:
    """What a run holds of a sole trader on the seller's own list, and of a query written about them."""
    return {
        "goal_json": GoalSpec(statement="Find 10 companies.", target_list=[TRADER, "Acme AB"],
                              exclusions=[KARIN, "klbygg.example"]).model_dump(),
        "plan_json": Plan(sentence=f"Start from {TRADER}.", seed_queries=[f'"{TRADER}" kontakt']).model_dump(),
        "options_json": RunOptions(target_list=[TRADER], brief=f"Börja med {KARIN}.").model_dump(),
    }


def _held_without_her(run: dict) -> None:
    assert "karin" not in _said([run["goal"], run["plan"], run["options"]])
    # a list entry that names her goes whole; a sentence keeps the rest of its words
    assert run["goal"]["target_list"] == ["Acme AB"] and run["goal"]["exclusions"] == ["klbygg.example"]
    assert run["plan"]["seed_queries"] == [] and run["plan"]["sentence"] == "Start from [erased on request] Bygg."
    assert run["options"]["target_list"] == []
    assert run["options"]["brief"] == "Börja med [erased on request]."


def test_an_erasure_reaches_the_goal_plan_and_options_a_run_was_made_from(store):
    _running(store)
    store.update_run(RUN, status="done", **_asked_for())

    report = store.erase_person_report(KARIN, TRADER_AT)

    _held_without_her(store.get_run(RUN))
    assert report["runs_rewritten"] == 1


def test_a_goal_plan_or_options_written_after_an_erasure_do_not_bring_the_name_back(store):
    _running(store)
    store.add_source(RUN, "fetch", lane="web_search", url=f"https://{TRADER_AT}/om", outcome="ok")
    store.erase_person(KARIN, TRADER_AT)

    store.update_run(RUN, **_asked_for())           # the run still holds them: it writes them again after its pause

    _held_without_her(store.get_run(RUN))


def test_an_erasure_reaches_what_a_real_run_stored_of_a_name_on_the_sellers_list(run_engine, store):
    name = "Zelda Provsson Testbygg"
    run, _ = run_engine(n_leads=3, target_list=[name], exclusions=["Zelda Provsson"])
    assert "zelda" in _said(run["goal"]) and "zelda" in _said(run["options"])

    store.erase_person("Zelda Provsson", "zeldaprovsson.example")

    after = store.get_run(run["id"])
    assert "zelda" not in _said([after["goal"], after["plan"], after["options"], after["result"]])


def test_an_erasure_during_a_pause_stays_applied_once_the_run_goes_on(settings, store):
    """Filed while the run waits for its seller, about a company on their own list: the run goes on, and neither what it
    stores nor what it sends afterwards holds the name."""
    async def parked(run_id: str, stage: str) -> None:
        for _ in range(2000):
            run = store.get_run(run_id)
            if run["status"] == "awaiting_user" and run["stage"] == stage:
                return
            await asyncio.sleep(0.01)
        raise AssertionError(f"never parked at {stage}")

    async def go() -> tuple[dict, list]:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(review=True, n_leads=3,
                                                            target_list=["Zelda Provsson Testbygg"]))
        await parked(run_id, "model")
        engine.approve(run_id, "model", {})
        await parked(run_id, "plan")
        store.erase_person("Zelda Provsson", "zeldaprovsson.example")
        llm = engine.handles[run_id].ctx.llm
        before = len(llm.received)
        engine.approve(run_id, "plan", {})
        await engine.handles[run_id].task
        return store.get_run(run_id), llm.received[before:]

    run, sent = asyncio.run(go())

    assert run["status"] == "done", run.get("error")
    assert "erased on request" not in _said(sent) and "zelda" not in _said(sent)
    assert "zelda" not in _said([run[column] for column in ("goal", "plan", "options", "result")])


# -- the ledger and the provenance record ------------------------------------------------------------------------------

def test_an_event_written_after_an_erasure_does_not_carry_the_name(store):
    _running(store)
    # what a run has written about the company before anyone asks: its pages, and no event that says its address
    store.add_source(RUN, "fetch", lane="web_search", url=f"https://{TRADER_AT}/om", outcome="ok")
    store.erase_person(KARIN, TRADER_AT)

    store.add_event(RUN, "lead", f"{TRADER}: company only", {"lead_id": short_id(TRADER_AT), "status": "company_only"})
    store.add_event(RUN, "info", f"{TRADER}: explored 2 page(s) looking for the sales owner", {"pages": 2})
    store.add_event(RUN, "replan", f"{KARIN}s Bygg: too little to go on", {"notes": [TRADER]})

    written = [e for e in store.events_after(RUN, 0) if e["kind"] != "erasure_applied"]
    assert [e["message"] for e in written] == [
        "[erased on request] Bygg: company only",
        "[erased on request] Bygg: explored 2 page(s) looking for the sales owner",
        "[erased on request]s Bygg: too little to go on"]
    assert written[2]["data"] == {"notes": ["[erased on request] Bygg"]} and "karin" not in _said(written)


def test_an_event_that_says_its_companys_address_is_searched_there(store):
    _running(store)
    store.erase_person(KARIN, TRADER_AT)

    store.add_event(RUN, "rejected", f"{TRADER}: failed hard criterion",
                    {"domain": TRADER_AT, "reason": "failed_hard_criterion"})

    assert store.events_after(RUN, 0)[-1]["message"] == "[erased on request] Bygg: failed hard criterion"


def test_a_provenance_row_written_after_an_erasure_does_not_carry_the_name(store):
    _running(store)
    store.erase_person(KARIN, TRADER_AT)

    # the company's own page, its address spelling the person, reached through a redirect that does too
    store.add_source(RUN, "fetch", lane="web_search", url=f"https://{TRADER_AT}/team/karin-lindqvist", title=TRADER,
                     snippet=f"{KARIN} svarar.", meta={"final_url": f"https://{TRADER_AT}/om/karin-lindqvist",
                                                       "role": "team"})
    # then what is asked and listed about it elsewhere
    store.add_source(RUN, "query", lane="web_search", query=f'"{TRADER}" kontakt')
    store.add_source(RUN, "hit", lane="web_search", url="https://press.example/ny-firma", title=f"{KARIN} startar eget")
    store.add_source(RUN, "hit", lane="web_search", url="https://press.example/virke", title="Virkespriser")

    rows = store.sources_after(RUN, 0)
    assert "karin" not in _said(rows)
    assert [(r["url"], r["title"], r["snippet"], r["query"]) for r in rows] == [
        ("", "", "", ""), ("", "", "", ""), ("https://press.example/ny-firma", "", "", ""),
        ("https://press.example/virke", "Virkespriser", "", "")]
    assert rows[0]["meta"] == {"role": "team"} and rows[0]["outcome"] == ""


def test_a_runs_error_written_after_an_erasure_does_not_carry_the_name(store):
    _running(store)
    store.add_source(RUN, "fetch", lane="web_search", url=f"https://{TRADER_AT}/om", outcome="ok")
    store.erase_person(KARIN, TRADER_AT)

    store.update_run(RUN, status="failed", error=f"ValidationError: input_value='{TRADER}'")

    assert store.get_run(RUN)["error"] == "ValidationError: input_value='[erased on request] Bygg'"


def test_an_erasure_takes_the_name_out_of_events_already_in_the_ledger(store):
    _running(store)
    store.add_event(RUN, "lead", f"{TRADER}: company only", {"note": TRADER, "domain": TRADER_AT})
    store.add_event(RUN, "stage", "Planning", {"stage": "plan"})

    store.erase_person(KARIN, TRADER_AT)

    events = store.events_after(RUN, 0)
    assert "karin" not in _said(events)
    assert events[0]["message"] == "[erased on request] Bygg: company only"
    assert events[0]["data"] == {"note": "[erased on request] Bygg", "domain": TRADER_AT}
    assert events[1]["message"] == "Planning"


def test_a_company_found_before_a_mid_run_erasure_is_not_noted_for_a_continuation_after_it(store, settings):
    _running(store)
    held = [Company(id="1", name=TRADER, domain=TRADER_AT, website=f"https://{TRADER_AT}/"),
            Company(id="2", name="Acme AB", domain="acme.example", website="https://acme.example/")]
    store.erase_person(KARIN, TRADER_AT)

    continuation.found(store, settings, RUN, held)      # discovery still holds what it found before the erasure

    assert [row["domain"] for row in store.rows("SELECT domain FROM run_candidates")] == ["acme.example"]


def test_a_first_mark_after_an_erasure_keeps_nothing_of_a_company_named_after_the_person(store, settings):
    """The stored result already has the name taken out, so the index can no longer tell from it who the company is."""
    _running(store)
    held = _lead(TRADER_AT, TRADER)
    store.update_run(RUN, status="done", result_json={"leads": [held], "rejected": []})
    store.erase_person(KARIN, TRADER_AT)

    marks.record(store, settings, RUN, held["id"], "won")

    assert [(event.company_key, event.facts) for event in marks.history(store)] == [("", {})]
    assert memory.companies(store) == []


# -- a workspace with nobody erased ------------------------------------------------------------------------------------

def test_with_no_erasure_on_file_a_write_is_stored_as_given_and_costs_one_lookup(store):
    result, asked = _result(), []
    _running(store)
    store._db.set_trace_callback(lambda sql: asked.append(sql) if "erasure_index" in sql else None)

    store.update_run(RUN, result_json=result)
    assert len(asked) == 1
    store.add_event(RUN, "lead", f"{TRADER}: company only", {"domain": TRADER_AT})
    assert len(asked) == 2
    store.add_source(RUN, "hit", lane="web_search", url=f"https://{TRADER_AT}/om", title=TRADER)
    assert len(asked) == 3

    store._db.set_trace_callback(None)
    assert _stored(store) == result and store.events_after(RUN, 0)[0]["message"] == f"{TRADER}: company only"
    assert store.sources_after(RUN, 0)[0]["title"] == TRADER


def test_an_erasure_at_another_company_changes_nothing(store):
    result = _result()
    _running(store)
    store.erase_person(NILS, "annan-ort.example")

    store.update_run(RUN, result_json=result)
    store.add_event(RUN, "lead", f"{TRADER}: company only", {"domain": TRADER_AT})

    assert _stored(store) == result and store.events_after(RUN, 0)[0]["message"] == f"{TRADER}: company only"


# -- what was stored under a company's older reading -------------------------------------------------------------------

def test_an_erasure_reaches_fingerprints_saved_before_the_suffix_table_knew_the_domain(store):
    """A firm under "co.at" was once read as "co.at" itself, and its page fingerprints are still filed so."""
    adaptive = store.path.parent / "adaptive.sqlite3"
    saved = ["co.at:/team:people",                       # as keyed then
             "co.at:acme.co.at/team:people",             # and with the site's own name after it
             "acme.co.at:/team:people",                  # as keyed now
             "other.example:/team:people"]
    con = sqlite3.connect(str(adaptive))
    con.execute("CREATE TABLE storage (id INTEGER PRIMARY KEY, url TEXT, identifier TEXT, element_data TEXT)")
    con.executemany("INSERT INTO storage(identifier,element_data) VALUES(?,'{}')", [(key,) for key in saved])
    con.commit()
    assert _fingerprints_for(store.path.parent, "acme.co.at") == 3      # what the report counts is what is deleted

    store.erase_person(KARIN, "acme.co.at")

    assert [r[0] for r in con.execute("SELECT identifier FROM storage")] == ["other.example:/team:people"]
    assert _fingerprints_for(store.path.parent, "acme.co.at") == 0
    con.close()


def test_an_erasure_reaches_an_assessment_cached_under_the_older_reading(store):
    store._run("INSERT INTO assessments(key,domain,created_at,json) VALUES('old','co.at','2026-12-01T00:00:00+00:00','{}')")
    store.put_assessment("other", "other.example", "{}")

    store.erase_person(KARIN, "acme.co.at")

    assert [r["key"] for r in store._all("SELECT key FROM assessments")] == ["other"]
