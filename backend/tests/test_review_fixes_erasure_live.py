"""An erasure or a deleted document while a run is going, and what later runs write, read and deliver afterwards.
Offline, synthetic companies and people only."""

from __future__ import annotations

import asyncio
import copy
import json
from types import SimpleNamespace

import httpx
import pytest

from phiuto import continuation, engine as engine_module, memory, named, places_google, store as store_module, understand
from phiuto.config import Settings
from phiuto.control import ControlPlane
from phiuto.engine import Engine
from phiuto.models import Company, Lead, RunOptions
from phiuto.store import Store
from tests.conftest import join
from tests.test_continuation import LOCAL, Session, _reading, one_at_a_time  # noqa: F401
from tests.test_review_fixes_erasure import RUN, _lead, _result, _running, _said, _stored, _study
from tests.test_review_fixes_seller_approval import (DECK, PERSON, REVIEWED, client, holds, parked, quoting,  # noqa: F401
                                                     stop)
from tests.test_seller_profile import read
from tests.test_understand_documents import add_text

TRADER = "Ragnhild Provsson Bygg"
NAME = "Ragnhild Provsson"


def erase_elsewhere(store: Store, name: str, domain: str) -> None:
    """As the server does it: on a connection of the erasure's own."""
    private = Store(store.path)
    try:
        private.erase_person_report(name, domain)
    finally:
        private.close()


def absent(name: str, *values: object) -> bool:
    return name.casefold() not in _said(values)


def everything(store: Store, run_id: str) -> list:
    return [store.get_run(run_id), store.events_after(run_id, 0), store.sources_after(run_id, 0, limit=500),
            store.export_all()]


# ── while the seller's site is being read ────────────────────────────────────


@pytest.mark.parametrize("seam, domain", [("_read_model", "bergslagen.example"), ("_read_model", "nordlys.example"),
                                          ("derive_strategy", "bergslagen.example")])
def test_an_erasure_made_while_the_seller_is_read_reaches_all_the_run_keeps(client, monkeypatch, domain, seam):
    karin = join(client, "karin@nordlys.example")
    workspaces, ws_id = client.app.state.workspaces, karin.workspace_id
    store = workspaces.store_for(ws_id)
    real, done = getattr(understand, seam), []

    async def then_erase(*args, **kwargs):
        out = await real(*args, **kwargs)
        if not done:
            done.append(1)
            await workspaces.erase_person(ws_id, PERSON, domain)        # in a thread, on its own connection
        return out

    monkeypatch.setattr(understand, seam, then_erase)
    run_id = karin.run_to("awaiting_user", options=REVIEWED)
    assert done and absent(PERSON, everything(store, run_id))

    shown = karin.get(f"/api/runs/{run_id}").json()
    body = {"stage": "model", "review_token": shown["review_token"],
            "model": {**shown["model"], "tone": "Short and plain."}}
    assert karin.post(f"/api/runs/{run_id}/approve", json=body).json() == {"ok": True}
    parked(store, run_id, "plan")
    assert absent(PERSON, everything(store, run_id))
    stop(client, karin, run_id)


def test_a_document_deleted_while_it_is_read_is_kept_nowhere(settings, store, monkeypatch):
    doc = add_text(store, "deck.md", "material", f"# Deck\n\n{DECK}\n")
    quoting(monkeypatch, DECK, f"upload://{doc['id']}/1")
    real = understand._read_model

    async def then_delete(*args, **kwargs):
        out = await real(*args, **kwargs)
        store.delete_document(doc["id"])
        return out

    monkeypatch.setattr(understand, "_read_model", then_delete)
    store.run_started("r1")                                     # as the engine does, before the run reads anything
    read(settings, store, "r1", documents=(doc["id"],))
    exported = store.export_all()
    assert not holds(store.get_run("r1")["model"], DECK) and not holds(store.get_run("r1")["strategy"], DECK)
    assert exported["seller_models"] == [] and exported["strategies"] == []


def test_a_deleted_list_stays_out_of_what_the_run_that_read_it_writes(settings, store):
    doc = add_text(store, "customers.csv", "customers", "Fiktivia Pumpar AB\n")
    for run_id in ("r1", "r2"):
        store.run_started(run_id)
        store.create_run(run_id, "https://nordlys.example", {})
    store.set_run_extras("r1", {"document_ids": [doc["id"]]})
    store.delete_document(doc["id"])
    for run_id in ("r1", "r2"):
        store.update_run(run_id, goal_json={"exclusions": ["Fiktivia Pumpar AB"]})
        store.add_source(run_id, "query", lane="web_search", query="Fiktivia Pumpar AB")
    assert store.get_run("r1")["goal"] == {"exclusions": []}
    assert store.sources_after("r1", 0)[0]["query"] == ""
    # a run that never read the list keeps what it was told itself
    assert store.get_run("r2")["goal"] == {"exclusions": ["Fiktivia Pumpar AB"]}
    assert store.sources_after("r2", 0)[0]["query"] == "Fiktivia Pumpar AB"


# ── where the run has not been ───────────────────────────────────────────────


@pytest.mark.parametrize("field", ["exclusions", "competitors", "target_list"])
def test_a_listed_name_erased_while_the_site_is_read_is_neither_stored_nor_searched(settings, store, monkeypatch,
                                                                                    field):
    derive, compile_goal, goals = engine_module.derive_product_model, engine_module.compile_goal, []

    async def then_erase(ctx, *args, **kwargs):
        out = await derive(ctx, *args, **kwargs)
        await asyncio.to_thread(erase_elsewhere, ctx.store, NAME, "rpbygg.example")
        return out

    def compiled(*args, **kwargs):
        goals.append(compile_goal(*args, **kwargs))
        return goals[-1]

    monkeypatch.setattr(engine_module, "derive_product_model", then_erase)
    monkeypatch.setattr(engine_module, "compile_goal", compiled)

    async def go() -> str:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=3, **{field: [TRADER, "Acme AB"]}))
        await engine.handles[run_id].task
        return run_id

    run_id = asyncio.run(go())
    assert store.get_run(run_id)["status"] == "done" and absent(NAME, everything(store, run_id))
    searched = getattr(goals[0], field)
    assert "Acme AB" in searched and TRADER not in searched, "what is searched with is cleared, not only what is kept"


def test_nothing_a_going_run_writes_brings_back_a_person_erased_where_it_has_not_been(store):
    post = (f"{PERSON}: my year as a builder", "https://forum.example/r/x/tora-syntetsson-1a2b")
    result = _result()
    result["studies"] = _study(post)
    store.run_started(RUN)
    _running(store, result)
    held = copy.deepcopy(result)
    erase_elsewhere(store, PERSON, "syntetbygg.example")        # no page of that company was ever read
    store.update_run(RUN, result_json=held, goal_json={"assumptions": [f"{PERSON} buys."]})
    store.set_run_strategy(RUN, {"segments": [{"proof": f"Says {PERSON}."}]})
    store.save_seller_model("k1", {"proof_points": [f"Says {PERSON}."]}, document_ids=["d1"])
    store.save_strategy("k1", {"segments": [{"proof": f"Says {PERSON}."}]})
    store.put_assessment("k", "other.example", json.dumps({"why": f"{PERSON} is the new CEO."}))
    store.put_payload("https://press.example/a", "https://press.example/a", 200, "text/html", f"<p>{PERSON}</p>")
    store.put_payload("https://syntetbygg.example/", "https://syntetbygg.example/", 200, "text/html", "<p>team</p>")
    store.add_event(RUN, "info", f"{PERSON} was read")
    store.add_source(RUN, "query", lane="web_search", query=PERSON)
    assert absent(PERSON, everything(store, RUN))
    assert _stored(store)["studies"]["reddit"]["top"][0] == {"title": "", "url": "", "snippet": ""}
    assert store.rows("SELECT 1 FROM assessments") == [] and store.rows("SELECT 1 FROM payloads") == []


def test_the_rows_a_going_run_keeps_elsewhere_lose_the_name_too(store):
    settings = Settings(offline=True, data_dir=store.path.parent)
    store.run_started(RUN)
    _running(store)
    store.erase_person(PERSON, "syntetbygg.example")
    other = Company(id="c", name=f"{PERSON} Sällskapet", domain="sallskapet.example",
                    website="https://sallskapet.example/", description=f"Founded by {PERSON}.")
    continuation.found(store, settings, RUN, [other])
    memory.remember_delivery(store, settings, RUN, [Lead(id="c", status="company_only", rank=1, company=other)])
    kept = [dict(row) for row in store.rows("SELECT * FROM run_candidates")]
    kept += [dict(row) for row in store.rows("SELECT * FROM company_memory")]
    assert len(kept) == 2 and absent(PERSON, kept)


def test_a_going_run_goes_through_its_own_companies_only(store, monkeypatch):
    """A writer once applied the erasure to every company of every run, holding the write lock over all of them."""
    settings = Settings(offline=True, data_dir=store.path.parent)
    earlier = Company(id="e", name="Plåt AB", domain="plat.example", website="https://plat.example/")
    named = Company(id="n", name="Fogar AB", domain="fogar.example", website="https://fogar.example/",
                    description=f"Founded by {PERSON}.")
    continuation.found(store, settings, "0123456789ab", [earlier])
    store.run_started(RUN)
    _running(store)
    store.erase_person(PERSON, "syntetbygg.example")
    # written by a hand that knew nothing of the erasure: only the run's own rows are gone through for the name
    store.write("UPDATE run_candidates SET company_json=?", (json.dumps(named.model_dump()),))
    continuation.found(store, settings, RUN, [named])
    kept = {row["run_id"]: row["company_json"] for row in store.rows("SELECT run_id, company_json FROM run_candidates")}
    assert absent(PERSON, kept[RUN]) and not absent(PERSON, kept["0123456789ab"])


@pytest.mark.parametrize("name", [PERSON, "Bo Ek", "Åsa Öl", "Å Ö", "李 伟"])
def test_an_erasure_finds_the_name_in_every_table_and_reads_no_row_that_cannot_hold_it(store, monkeypatch, name):
    settings = Settings(offline=True, data_dir=store.path.parent)
    others = [Company(id=str(n), name=f"Fjord {n} AS", domain=f"fjord{n}.example", website=f"https://fjord{n}.example/")
              for n in range(30)]
    hidden = name[:1] + "\u00ad" + name[1:]                  # a soft hyphen nobody sees parts the name's first word
    holders = [Company(id=f"h{n}", name="Fogar AB", domain=f"fogar{n}.example", website=f"https://fogar{n}.example/",
                       description=f"Founded by {spelt}.") for n, spelt in enumerate((name, name.upper(), hidden))]
    continuation.found(store, settings, RUN, [*others, *holders])
    facts = json.dumps({"title": f"Chef, {name}"}, ensure_ascii=False)
    for key, said in [(c.domain, "{}") for c in others] + [("fogar.example", facts)]:
        store.write("INSERT INTO mark_events(ts,run_id,lead_id,company_key,mark,facts_json) VALUES('2026-12-01',?,'l',?,'won',?)",
                    (RUN, key, said))
    memory.remember_delivery(store, settings, RUN, [
        Lead(id=c.id, status="company_only", rank=1, company=c)
        for c in [*others, Company(id="m", name=f"{name} Sällskapet", domain="sallskapet.example", website="")]])

    read_ = []
    real = store_module._scrubber

    def counting(names):
        scrub = real(names)

        def scrubbed(value):
            read_.append(value)
            return scrub(value)

        scrubbed.__dict__.update(scrub.__dict__)
        return scrubbed

    monkeypatch.setattr(store_module, "_scrubber", counting)
    store.erase_person(name, "somebody.example")
    kept = [[dict(row) for row in store.rows(f"SELECT * FROM {table}")]
            for table in ("run_candidates", "mark_events", "company_memory")]
    said = named.fold(json.dumps(kept, ensure_ascii=False))
    assert named.fold(name) not in said and [len(rows) for rows in kept] == [33, 31, 31]
    if name not in ("Å Ö", "Åsa Öl"):       # no consonant, and an "s" before an "l", which every company's record has: all are read
        assert len(read_) == 5                              # the three companies, the mark and the remembered name


def test_a_run_that_has_ended_is_forgotten_with_what_it_was_handed(store):
    _running(store, run_id="left")          # a row that says "running", which no task works on
    store.run_started(RUN)
    erase_elsewhere(store, PERSON, "syntetbygg.example")
    assert [since.names for since in store._handed(RUN)] == [[PERSON.casefold()]]
    store.run_ended(RUN)
    assert store._handed() == [] and store._file not in store_module._going


# ── as narrow as the erasure's own matcher, no narrower ──────────────────────

LONG_AND_INFLECTED = [
    ("Ana Maria del Carmen Rosa de la Vega", "Ny vd: Ana Maria del Carmen Rosa de la Vega."),
    ("Anna-Karin Birgitta von der Esch-Lund", "Kontakt Anna-Karin Birgitta von der Esch-Lund."),
    ("Matti Virtanen", "Kysy: Matti Virtanenille."),
    ("Juha Salo", "Juha Salon yritys kasvaa."),
]


@pytest.mark.parametrize("name, text", LONG_AND_INFLECTED)
@pytest.mark.parametrize("going", [True, False], ids=["a going run", "a later run"])
def test_long_names_and_case_endings_do_not_come_back(store, name, text, going):
    result = {"leads": [_lead("acme.example", "Acme AB", quote=text)]}
    held = copy.deepcopy(result)
    if going:
        store.run_started(RUN)
        _running(store, {"leads": []})
    store.erase_person(name, "acme.example")
    if not going:
        _running(store, {"leads": []})
    store.update_run(RUN, result_json=held)
    assert "[erased on request]" in _stored(store)["leads"][0]["company"]["evidence"][0]["quote"]


# ── a list entry is taken whole, on the edges of its words ───────────────────


def test_a_short_name_does_not_take_an_entry_that_only_holds_its_letters(store):
    kept = {"exclusions": ["Roman Lindberg AB", "An Linder AB"], "competitors": ["Nordli Navigation", "Li Navigation"]}
    theirs = ["Li Na Konsult", "An Lis Bygg", "Karin Lindqvists Bygg"]
    options = {key: [*value] for key, value in kept.items()}
    options["target_list"] = theirs
    store.create_run("r1", "https://nordlys.example", options)
    store.save_seller_model("k1", {"competitors": ["Nordli Navigation", "Li Navigation"]})
    for name in ("Li Na", "An Li", "Karin Lindqvist"):
        store.erase_person(name, "x.example")
    assert store.get_run("r1")["options"] == {**kept, "target_list": []}
    assert store.latest_seller_model()["competitors"] == ["Nordli Navigation", "Li Navigation"]


# ── an erased company is neither read nor delivered again ────────────────────


def test_an_erased_sole_trader_is_neither_read_nor_delivered_again(run_engine, store):
    store.erase_person_report("Hallsta Verkstad", "hallsta-verkstad.example")
    for _ in range(2):
        run, result = run_engine(n_leads=3, include_seen=False)
        assert result.leads
        assert absent("hallsta", run["result"], run["events"], store.sources_after(run["id"], 0, limit=500))


def test_a_search_the_clock_cuts_does_not_list_an_erased_company_by_its_address(settings, store, monkeypatch):
    store.erase_person("Karin Lindqvist", "karinlindqvist.example")
    known = {"nordlys.example"}

    async def cut(_ctx, wave, default):
        known.update(("karinlindqvist.example", "klbygg.example"))          # taken in, and then the clock
        wave.close()
        return default, True

    async def wave() -> list[Company]:
        return []

    monkeypatch.setattr(engine_module, "_in_time", cut)
    rejected: list = []
    ctx = SimpleNamespace(s=settings, run_id=RUN)
    asyncio.run(Engine(settings, store)._discover(ctx, wave(), known, rejected))
    assert [r.domain for r in rejected] == ["klbygg.example"]


def test_a_continuation_does_not_carry_a_lead_that_has_since_been_erased(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, "nordlys.example", RunOptions(n_leads=8))
        _, old = await s.finish(old_id)
        gone = old.leads[0].company
        s.store.erase_person(gone.name.removesuffix(" AB"), gone.domain)
        _reading(monkeypatch)
        _, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        assert gone.domain not in {lead.company.domain for lead in new.leads}
        assert len(new.leads) >= len(old.leads) - 1

    asyncio.run(body())


def test_an_erased_company_is_not_looked_up_on_google_maps(tmp_path):
    settings = Settings(data_dir=tmp_path, google_maps_api_key="fake-" + "x" * 34, google_maps_check=True,
                        google_maps_ack=True)
    store, asked = Store(settings.db_path), []
    store.erase_person("Hallsta Verkstad", "hallsta-verkstad.example")
    company = {"id": "c1", "domain": "hallsta-verkstad.example", "website": "https://hallsta-verkstad.example"}

    def google(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, json={})

    for name in ("[erased on request] AB", "Hallsta Verkstad AB"):
        with pytest.raises(places_google.Refused) as refused:
            asyncio.run(places_google.check(store, settings, run_id=RUN, company={**company, "name": name},
                                            transport=httpx.MockTransport(google)))
        assert refused.value.code == "maps_not_sent"
    assert asked == []


# ── another workspace's erasure ──────────────────────────────────────────────


def test_another_workspace_writes_no_company_named_after_a_person_erased_elsewhere(tmp_path):
    control = ControlPlane(tmp_path / "control.sqlite3", "fake-" + "s" * 40)
    pepper = control.erasure_pepper()
    a, b = (Store(tmp_path / n / "ws.sqlite3", pepper=pepper, is_globally_erased=control.is_erased_hash,
                  on_erase=control.add_erasure_hash) for n in ("a", "b"))
    a.erase_person("Karin Lindqvist", "klbygg.example")
    _running(b, {"leads": [_lead("klbygg.example", "Karin Lindqvist Bygg", quote="Firman drivs av Karin Lindqvist.")]})
    b.add_event(RUN, "info", "Read Karin Lindqvist Bygg", {"domain": "klbygg.example"})
    assert absent("Lindqvist", _stored(b), b.events_after(RUN, 0))
    assert b.holds_erased(["Karin Lindqvist"], "klbygg.example")
    # what says only WHERE suppresses nobody, and is not listed as a suppression
    assert [entry["hash"] for entry in control.list_erasures()] == [a.person_hash("Karin Lindqvist", "klbygg.example")]
    a.close()
    b.close()
    control.close()
