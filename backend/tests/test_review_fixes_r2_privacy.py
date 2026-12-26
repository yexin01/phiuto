"""Erasure and deletion across processes, runs that start while an erasure works, short names in lists and rules,
versions saved from what an erasure reaches, and what one erasure costs a run's writes. Offline, synthetic companies
and people only."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from phiuto import marks, memory
from phiuto import store as store_module
from phiuto import tenancy
from phiuto.config import BACKEND_DIR
from phiuto.control import ControlPlane
from phiuto.store import Store
from tests.conftest import BASE_URL, CSRF, SITE, canary_key, join, service_secret
from tests.test_memory import _remember
from tests.test_public_mode import VISITOR, held, public_runs
from tests.test_review_fixes_seller_approval import PERSON, REVIEWED, SAID, client, parked, stop  # noqa: F401
from tests.test_understand_documents import add_text

TERMINAL_RUN = "c" * 12          # a run `python -m phiuto run`, or a timer's tick, is working on


def absent(name: str, *values: object) -> bool:
    return name.casefold() not in json.dumps(values, ensure_ascii=False, default=str).casefold()


# ── another process is searching ─────────────────────────────────────────────


def admin_erase(data_dir: Path, name: str, domain: str) -> subprocess.CompletedProcess:
    """The operator's command, as DEPLOY.md runs it: a process of its own, beside the server."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PHIUTO") and "proxy" not in k.lower()}
    env.update(PHIUTO_MODE="hosted", PHIUTO_SECRET=service_secret(), PHIUTO_PUBLIC_URL=BASE_URL,
               PHIUTO_DATA_DIR=str(data_dir), PHIUTO_OFFLINE="1", PHIUTO_ALLOWED_HOSTS="127.0.0.1",
               OPENAI_API_KEY=canary_key())
    return subprocess.run([sys.executable, "-m", "phiuto", "admin", "erase", "--name", name, "--domain", domain],
                          env=env, capture_output=True, text=True, cwd=str(BACKEND_DIR), timeout=120, check=False)


def test_the_operators_erasure_is_not_finished_while_the_server_is_searching(client, settings):
    karin = join(client, "karin@nordlys.example")
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    run_id = karin.run_to("awaiting_user", options=REVIEWED)

    during = admin_erase(settings.data_dir, PERSON, "nordlys.example")

    assert during.returncode != 0, during.stdout
    assert "NOT finished" in during.stdout and karin.workspace_id in during.stdout
    assert "not finished" in during.stderr
    assert absent(PERSON, during.stdout, during.stderr), "the command never repeats the name"

    stop(client, karin, run_id)
    after = admin_erase(settings.data_dir, PERSON, "nordlys.example")

    assert after.returncode == 0, after.stderr
    assert "NOT finished" not in after.stdout
    assert absent(PERSON, store.get_run(run_id), store.export_all())


def test_the_servers_own_search_is_handed_the_erasure_and_does_not_count(client):
    karin = join(client, "karin@nordlys.example")
    run_id = karin.run_to("awaiting_user", options=REVIEWED)

    report = karin.post("/api/erase", json={"name": PERSON, "domain": "nordlys.example"}).json()

    assert "searches_going" not in report
    stop(client, karin, run_id)


def test_the_servers_erasure_is_not_finished_while_a_terminal_search_is_going(serve):
    local = serve()
    store = local.app.state.workspaces.store_for("local")
    store.create_run(TERMINAL_RUN, "https://nordlys.example", {})
    claim = tenancy.claim_run(store.path.parent, TERMINAL_RUN)
    erasure = {"name": PERSON, "domain": "nordlys.example"}
    try:
        report = local.post("/api/erase", json=erasure, headers=CSRF).json()
        assert report["searches_going"] == 1
        ledger = store.events_after(store_module.WORKSPACE_LEDGER, 0)
        assert [e["data"] for e in ledger if e["kind"] == "erasure_incomplete"] == [{"searches_going": 1}]
    finally:
        tenancy.release_run(store.path.parent, TERMINAL_RUN, claim)

    assert "searches_going" not in local.post("/api/erase", json=erasure, headers=CSRF).json()


def test_a_document_is_not_reported_deleted_while_a_terminal_search_is_going(serve):
    local = serve()
    store = local.app.state.workspaces.store_for("local")
    doc = add_text(store, "deck.md", "material", "# Deck\n\nFiktivia Pumpar cut its reporting time in half.\n")
    claim = tenancy.claim_run(store.path.parent, TERMINAL_RUN)
    try:
        refused = local.delete(f"/api/documents/{doc['id']}", headers={**CSRF, "Content-Type": "application/json"})
        assert refused.status_code == 409 and refused.json()["code"] == "search_going"
        assert store.get_document(doc["id"]) is not None
    finally:
        tenancy.release_run(store.path.parent, TERMINAL_RUN, claim)

    gone = local.delete(f"/api/documents/{doc['id']}", headers={**CSRF, "Content-Type": "application/json"})
    assert gone.status_code == 200 and store.get_document(doc["id"]) is None


def test_where_no_claim_can_be_read_every_search_that_says_it_is_going_counts(store, monkeypatch):
    monkeypatch.setattr(tenancy, "fcntl", None)
    store.create_run(TERMINAL_RUN, "https://nordlys.example", {})
    assert tenancy.searched_elsewhere(store) == {TERMINAL_RUN}
    store.update_run(TERMINAL_RUN, status="done")
    assert tenancy.searched_elsewhere(store) == set()


def test_a_run_taken_off_the_books_is_claimed_until_it_ends_and_no_longer(settings):
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held())
        scout = runs.start_public(SITE, client_ip=VISITOR)
        live = runs._live[scout.run_id]
        ws_dir = live.store.path.parent
        runs._off_the_books(live)               # abandoned by the watchdog: it may still write
        assert tenancy.claimed_elsewhere(ws_dir, scout.run_id)
        live.task.cancel()
        await asyncio.wait([live.task])
        await asyncio.sleep(0)
        assert not tenancy.claimed_elsewhere(ws_dir, scout.run_id), "a later erasure must be able to finish"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


# ── a search that starts while an erasure is still working ───────────────────


def quoting_model(quote: str, url: str) -> dict:
    return {"seller_site": "nordlys.example",
            "value_props": [{"value": "Reporting in half the time", "status": "stated",
                             "evidence": [{"quote": quote, "url": url}]}]}


def test_a_search_that_starts_while_an_erasure_works_is_handed_the_name(store, monkeypatch):
    real = Store._purge_payloads
    late = "a" * 12

    def meanwhile(self, *args):                 # as ``Engine.start``, while the page cache is being searched
        store.run_started(late)
        return real(self, *args)

    monkeypatch.setattr(Store, "_purge_payloads", meanwhile)
    private = Store(store.path)
    private.erase_person_report(PERSON, "bergslagen.example")
    private.close()

    # written from copies read before they were rewritten; nothing here names the person's company by address, so
    # only the hand-over can tell
    store.create_run(late, "https://nordlys.example", {})
    store.update_run(late, model_json=quoting_model(SAID, "https://nordlys.example/about"))
    store.add_event(late, "info", f"Read a quote by {PERSON}")
    store.save_seller_model("k", quoting_model(SAID, "https://nordlys.example/about"))

    assert absent(PERSON, store.get_run(late), store.events_after(late, 0), store.export_all())
    store.run_ended(late)
    assert store._handed() == [], "the name is forgotten with the last of those runs"


def test_an_erasure_that_fails_keeps_nobodys_name_in_memory(store, monkeypatch):
    def broken(self, *args):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(Store, "_purge_payloads", broken)
    with pytest.raises(sqlite3.OperationalError):
        store.erase_person_report(PERSON, "bergslagen.example")

    assert store._handed() == []


# ── short names in what somebody typed or switched on ────────────────────────

LISTS = {"exclusions": ["Roman Lindberg AB", "An Linder AB", "Acme AB"], "competitors": ["Nordli Navigation"],
         "target_list": ["Karin Lindqvistbyggen AB"]}
RULES = [("disqualifier", {"reason": "wrong_sector", "value": "urban lighting"}),
         ("competitor", {"name": "Nordli Navigation AB", "domain": "nordli.example"}),
         ("persona_title", {"title": "Sales and Marketing Lead"})]


def standing_scout(store: Store, options: dict) -> None:
    store.write("INSERT INTO watches(id,created_at,state,website,options_json,source_run_id,model_id,cadence_days,"
                "budget_eur,max_minutes,month_cap_eur,next_due_at) VALUES('w1','2026-12-01T00:00:00+00:00','active',"
                "'https://nordlys.example',?,'r1','m',7,3,10,12,'2027-01-01T00:00:00+00:00')", (json.dumps(options),))


def switched_on(store: Store, rules: list) -> None:
    for i, (kind, value) in enumerate(rules):
        store.write("INSERT INTO rules(kind,ident,value_json,preview_json,state,created_at) "
                    "VALUES(?,?,?,?,'active','2026-12-01')",
                    (kind, str(i), json.dumps(value), json.dumps({"marked_good": [], "note": "Roman Lindberg AB"})))


def scout_options(store: Store) -> dict:
    return json.loads(store.row("SELECT options_json FROM watches WHERE id='w1'")["options_json"])


def test_erasing_a_short_name_leaves_other_companies_in_lists_and_rules(store):
    standing_scout(store, {**LISTS, "brief": "We sell to Roman Lindberg and the like."})
    switched_on(store, RULES)
    goal = {"competitors": ["Roman Lindberg AB"], "persona_titles": ["Sales and Marketing Lead"],
            "criteria": [{"text": "Your rule: not urban lighting"}]}
    store.create_run("r1", "https://nordlys.example", {})
    store.update_run("r1", goal_json=goal)

    for name in ("Li Na", "An Li", "Es An"):
        store.erase_person(name, "unrelated.example")

    assert scout_options(store) == {**LISTS, "brief": "We sell to Roman Lindberg and the like."}
    assert [r["kind"] for r in store.rows("SELECT kind FROM rules ORDER BY rowid")] == [kind for kind, _ in RULES]
    assert all(json.loads(r["preview_json"])["note"] == "Roman Lindberg AB"
               for r in store.rows("SELECT preview_json FROM rules"))
    assert store.get_run("r1")["goal"] == goal


def test_an_entry_or_a_rule_that_does_name_the_person_still_goes(store):
    standing_scout(store, {"exclusions": ["An Li Bygg", "An Lis Måleri", "Roman Lindberg AB"],
                           "brief": "Like An Li, and Roman Lindberg."})
    switched_on(store, [("competitor", {"name": "An Li Bygg", "domain": "anlibygg.example"}), *RULES])

    store.erase_person("An Li", "unrelated.example")

    options = scout_options(store)
    assert options["exclusions"] == ["Roman Lindberg AB"] and absent("An Li,", options["brief"])
    assert [r["kind"] for r in store.rows("SELECT kind FROM rules ORDER BY rowid")] == [kind for kind, _ in RULES]


# ── a version saved after an erasure ─────────────────────────────────────────


@pytest.mark.parametrize("domain, url", [("nordlys.example", "https://nordlys.example/about"),
                                         ("partner.example", "https://partner.example/news")])
def test_a_version_saved_after_an_erasure_does_not_hold_what_the_index_can_find(store, domain, url):
    store.erase_person(PERSON, domain)          # the seller's own site, or a site the version quotes

    store.save_seller_model("k", quoting_model(SAID, url), status="approved")
    store.save_strategy("k", {**quoting_model(SAID, url), "segments": []}, status="approved")

    exported = store.export_all()
    assert exported["seller_models"] and exported["strategies"]
    assert absent(PERSON, exported)


def test_a_version_is_checked_at_the_companies_its_run_has_written_about(store):
    store.erase_person(PERSON, "bergslagen.example")
    run_id = "a" * 12
    store.create_run(run_id, "https://nordlys.example", {})
    store.add_source(run_id, "fetch", lane="web_search", url="https://bergslagen.example/")

    store.save_seller_model("k", quoting_model(SAID, "https://nordlys.example/about"), run_id=run_id)

    assert absent(PERSON, store.export_all()["seller_models"])


def test_the_approved_version_holds_nothing_the_seller_was_not_shown(client):
    karin = join(client, "karin@nordlys.example")
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    assert karin.post("/api/erase", json={"name": PERSON, "domain": "nordlys.example"}).status_code == 200
    run_id = karin.run_to("awaiting_user", options=REVIEWED)
    shown = karin.get(f"/api/runs/{run_id}").json()
    assert absent(PERSON, shown)

    karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model", "review_token": shown["review_token"],
                                                    "model": {**shown["model"], "tone": "Short."}})
    parked(store, run_id, "plan")

    assert store.latest_seller_model(status="approved")
    assert absent(PERSON, store.export_all()["seller_models"])
    stop(client, karin, run_id)


# ── what one erasure costs a run's writes ────────────────────────────────────

# names as pages write them: other Unicode forms, ligatures and full-width letters, case endings, addresses
NFD = "A\u030asa O\u0308berg"
ERASED = ["Karin Lindqvist", "Åsa Öberg", "Li Na", "Juha Salo", "Ragnhild Provsson Jr.", "Jean-Pierre Testeur",
          "Finn Fiktivsson", "Kalle Mhz"]
SPELT = [f"{NFD} leder inköp.", "KARIN LINDQVISTS bygg och måleri", "Juha Salon tiimi, soita Juha Salolle",
         "li na.", "https://bolag.example/team/karin-lindqvist", "Vår vd:\u00a0Ragnhild Provsson Jr. svarar.",
         "Ｋａｒｉｎ Ｌｉｎｄｑｖｉｓｔ", "Jean-Pierre Testeur & co", "\ufb01nn \ufb01ktivsson", "Kalle \u3392 ①",
         "Nordli Navigation, An Linder, İstanbul ǅ ℌ ẞ"]


def as_before(store: Store, values: list, company: str) -> set[str]:
    """What the index answers when every name the values could spell is folded and asked afresh."""
    index = store._index()
    found = set()
    for name in store_module._offered(values):
        hashes = [store_module._index_hash(store._pepper, form, store_module._norm_domain(company))
                  for form in store_module._name_forms(name)]
        if store_module.can_erase(name) and any(h in index or store._is_globally_erased(h) for h in hashes):
            found.add(store_module._norm_name(name))
    return found


def test_the_foldings_asked_are_those_is_erased_asks():
    names = {name for name in store_module._offered(SPELT) if not name.startswith(store_module._IN_ADDRESS)}
    for name in names | set(SPELT) | {"", "  Åsa   ÖBERG ", "㎒", "ᴬ b"}:
        folded, older = store_module._norm_name(name), " ".join(name.casefold().split())
        assert store_module._name_forms(name) == tuple(dict.fromkeys((store_module._key(folded), folded, older))), name


def shared(tmp_path: Path, *names: str, together: bool = True) -> tuple[ControlPlane, list[Store], list[str]]:
    """Two workspaces on one server, and the hashes asked of its shared index. ``together``: as a server wires it, many
    hashes in one question."""
    control = ControlPlane(tmp_path / "control.sqlite3", "fake-" + "s" * 40)
    asked: list[str] = []

    def is_erased_hash(h: str) -> bool:
        asked.append(h)
        return control.is_erased_hash(h)

    def erased_among(hashes: list[str]) -> set[str]:
        asked.extend(hashes)
        return control.erased_among(hashes)

    stores = [Store(tmp_path / n / "ws.sqlite3", pepper=control.erasure_pepper(), is_globally_erased=is_erased_hash,
                    on_erase=control.add_erasure_hash, globally_erased_among=erased_among if together else None)
              for n in names]
    return control, stores, asked


@pytest.mark.parametrize("together", [True, False])
def test_answers_that_are_reused_are_the_answers_asked_afresh(tmp_path, together, monkeypatch):
    monkeypatch.setattr(store_module, "_ASKED_AT_ONCE", 3)           # the seams between two questions too
    control, (mine, other), _asked = shared(tmp_path, "a", "b", together=together)
    companies = ["bolag0.example", "bolag1.example", "bolag2.example"]
    for name, company in zip(ERASED, companies * 3):
        (mine if company == "bolag0.example" else other).erase_person(name, company)

    def compare() -> set[str]:
        everything: set[str] = set()
        for company in companies:
            found = set(mine._erased_written(mine._index(), company, [company], SPELT))
            assert found == as_before(mine, SPELT, company), company
            everything |= found
        return everything

    first = compare()
    assert {"karin lindqvist", "åsa öberg", "li na", "juha salo", "finn fiktivsson", "jean-pierre testeur"} <= first
    assert compare() == first                                                   # answered from what was kept

    other.erase_person("Nordli Navigation", "bolag1.example")                   # another workspace, meanwhile
    assert "nordli navigation" in compare()

    # filed by another process in this workspace's own index, as ``admin erase`` does: no count here moves
    mine.write("INSERT INTO erasure_index(hash,created_at) VALUES(?,'2026-12-25')",
               (mine.person_hash("An Linder", "bolag2.example"),))
    mine.write("INSERT OR IGNORE INTO erasure_index(hash,created_at) VALUES(?,'2026-12-25')",
               (mine._digest(mine._pepper, store_module._SOMEBODY, "bolag2.example"),))
    assert "an linder" in compare()
    for one in (mine, other):
        one.close()
    control.close()


def test_a_runs_next_snapshot_asks_only_about_what_is_new(tmp_path):
    control, (mine, other), asked = shared(tmp_path, "a", "b")
    other.erase_person("Karin Lindqvist", "bolag0.example")
    lead = {"company": {"name": "Bolag Noll AB", "domain": "bolag0.example"}, "why": ["Reports by hand every month."],
            "person": {"name": "Sven Fiktivsson"}, "buying_group": []}
    result = {"leads": [lead], "rejected": [], "studies": {}}
    mine.create_run("r1", "https://seller.example", {})
    mine.update_run("r1", result_json=result)
    asked.clear()

    mine.update_run("r1", result_json=result)

    # the person record is asked about every time (``is_erased``: one name, this pepper, either word first, and as it was
    # folded before), the words only once
    assert len(asked) <= 3, len(asked)

    lead["why"] = [*lead["why"], "Firman drivs av Karin Lindqvist."]
    mine.update_run("r1", result_json=result)
    assert absent("Karin Lindqvist", mine.get_run("r1")["result"])
    for one in (mine, other):
        one.close()
    control.close()


def test_a_short_name_leaves_a_company_that_only_holds_its_letters_in_memory_marks_and_candidates(store, settings):
    # "An Li" works at Roman Lindberg AB: the letters are in the company's name and domain, the person is not
    _remember(store, settings, "roman-lindberg.example", "Roman Lindberg AB", "won")
    _remember(store, settings, "an-li.example", "An Li Konsult", "bad_fit")
    candidate = {"id": "c1", "name": "Roman Lindberg AB", "domain": "roman-lindberg.example",
                 "website": "https://roman-lindberg.example", "description": "German lingerie"}
    store.write("INSERT INTO run_candidates(run_id,domain,company_json,status,ts) VALUES(?,?,?,'found',?)",
                ("a" * 12, candidate["domain"], json.dumps(candidate), "2026-01-01T00:00:00+00:00"))
    before = marks.history(store, company_key="roman-lindberg.example")

    store.erase_person("An Li", "roman-lindberg.example")
    store.erase_person("An Li", "an-li.example")

    assert {row["company_key"]: row["name"] for row in memory.companies(store)} == {
        "roman-lindberg.example": "Roman Lindberg AB"}
    assert marks.history(store, company_key="roman-lindberg.example") == before and before[0].facts
    [row] = store.rows("SELECT company_json FROM run_candidates")
    assert json.loads(row["company_json"]) == candidate
    assert not memory.is_erased_company(store, "roman-lindberg.example", "Roman Lindberg AB")
    assert memory.is_erased_company(store, "an-li.example", "An Li Konsult")
