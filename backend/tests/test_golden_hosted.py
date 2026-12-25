"""The golden run, hosted (design spec §14: "golden run extended with a document and a playbook").

One workspace, three runs through the supervisor — hosted ``Hosting`` with a dummy secret built at
runtime, offline ``Settings``, no key — with a markdown deck, a customers list whose PERSON columns
are planted with markers, and a PDF that only a model can read. The first run derives the Product
Model and the playbook and reads the PDF on the (offline) key; the second reuses both for nothing;
the third is told to refresh and derives again. Everything ``tests/test_golden.py`` proves about the
plain run must still hold with a playbook in front of the search, and nothing planted in a person
column may exist anywhere under the data directory, write-ahead log included.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from phiuto import documents
from phiuto.config import Settings
from phiuto.deliver import PLAYBOOK_FACT, PLAYBOOK_MATCH
from phiuto.engine import Engine
from phiuto.models import ProductModel, RunOptions, RunResult
from phiuto.store import Store
from phiuto.strategy import GtmStrategy
from phiuto.tenancy import Runs, Workspaces
from tests.conftest import hosted_config
from tests.test_golden import INVENTED_PEOPLE, by_company

WS = "a" * 12
SITE = "nordlys.example"
DECK_SENTENCE = "Nordlys connects plant data straight into the CSRD report, so no consultant is needed."
DECK = ("# Nordlys sales deck (synthetic test data)\n\n" + DECK_SENTENCE +
        "\n\nWe sell to manufacturers in Sweden that run their own production sites.\n")
# Småland Plast AB is a company the golden search returns: on the seller's list it must be refused
CUSTOMERS_CSV = ("Company,Contact person,Email,Phone\n"
                 "Småland Plast AB,Planted Personsson,planted.personsson@smaland-plast.example,+46 70 123 45 67\n"
                 "Kund Ett AB,Secret Kontaktsson,secret.kontaktsson@kund-ett.example,070-987 65 43\n")
PERSON_MARKERS = ("Planted Personsson", "Secret Kontaktsson", "Personsson", "Kontaktsson", "planted.personsson",
                  "secret.kontaktsson", "123 45 67", "987 65 43")
PDF = b"%PDF-1.7\n% synthetic test bytes, never a real document\n"
ONE_PAGER = "nordlys-one-pager.pdf"             # answered by its own transcript fixture
STRATEGY_SEAMS = ("strategy.segments", "strategy.market", "strategy.rivals", "strategy.buyers", "strategy.critic",
                  "strategy.synthesis", "strategy.lite")


def _add(store: Store, name: str, kind: str, data: bytes) -> dict[str, Any]:
    """Stored as the upload route stores it: what may be KEPT for the kind, never the file."""
    extracted = documents.extract(name, data)
    return store.add_document(name=name, kind=kind, doc_type=extracted.doc_type, sha256=hashlib.sha256(data).hexdigest(),
                              size=len(data), text=documents.storable_text(kind, extracted), provenance="parsed",
                              warnings=[*extracted.warnings, *documents.list_warnings(kind, extracted)])


def _add_pdf(store: Store, ws_dir: Path, name: str, data: bytes) -> dict[str, Any]:
    sha = hashlib.sha256(data).hexdigest()
    doc = store.add_document(name=name, kind="material", doc_type="pdf", sha256=sha, size=len(data),
                             status="needs_transcription")
    path = documents.original_path(ws_dir, sha)             # the one original that is kept, where the server keeps it
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o600)
    return doc


def residue(root: Path, markers: tuple[str, ...]) -> dict[str, list[str]]:
    """Every file under ``root`` (databases, -wal, -shm, uploads) that holds one of ``markers``."""
    found: dict[str, list[str]] = {}
    for file in sorted(root.rglob("*")):
        if file.is_file():
            data = file.read_bytes()
            hits = [m for m in markers if m.encode("utf-8") in data]
            if hits:
                found[str(file.relative_to(root))] = hits
    return found


def seams(run: dict[str, Any]) -> set[str]:
    return {c["seam"] for c in run["result"]["costs"]}


@pytest.fixture
def hosted(settings: Settings):
    """Three runs in one hosted workspace — derive, reuse, refresh — and what was on disk in between."""
    hosting = hosted_config()
    ws = Workspaces(settings, hosting)
    ws_dir = ws.dir_for(WS)
    store = ws.store_for(WS)
    deck = _add(store, "nordlys-deck.md", "material", DECK.encode("utf-8"))
    customers = _add(store, "kunder.csv", "customers", CUSTOMERS_CSV.encode("utf-8"))
    pdf = _add_pdf(store, ws_dir, ONE_PAGER, PDF)
    original = documents.original_path(ws_dir, pdf["sha256"])
    assert original.is_file()
    extras = {"document_ids": [deck["id"], customers["id"], pdf["id"]], "strategy": "auto", "refresh": False,
              "user_id": "u1", "workspace_id": WS}
    handles: dict[str, Any] = {}

    class Capturing(Engine):
        def start(self, website: str, options: RunOptions) -> str:
            run_id = super().start(website, options)
            handles[run_id] = self.handles[run_id]      # the supervisor drops it when the run ends
            return run_id

    async def body() -> tuple[list[dict[str, Any]], dict[str, list[str]], bool]:
        runs = Runs(ws, settings, hosting, engine_factory=Capturing)
        out: list[dict[str, Any]] = []
        for more in ({}, {}, {"refresh": True}):
            # the later runs ask for the same companies again, which the workspace would otherwise skip (ADR-0024)
            run_id = runs.start(WS, SITE, RunOptions(n_leads=4, include_seen=bool(out)), extras={**extras, **more})
            await runs.wait(run_id)
            run = store.get_run(run_id)
            assert run is not None
            run["events"] = store.events_after(run_id, 0)
            run["_llm"] = handles[run_id].ctx.llm
            out.append(run)
        wal = any(p.name.endswith("-wal") for p in settings.data_dir.rglob("*"))
        while_open = residue(settings.data_dir, PERSON_MARKERS)
        await runs.shutdown()
        return out, while_open, wal

    runs, while_open, wal = asyncio.run(body())
    assert wal, "the write-ahead log was not there to be scanned"
    reopened = Store(ws_dir / "phiuto.sqlite3")
    yield SimpleNamespace(runs=runs, store=reopened, ws_dir=ws_dir, data_dir=settings.data_dir, deck=deck,
                          customers=customers, pdf=pdf, original=original, while_open=while_open)
    reopened.close()


def test_the_hosted_run_finishes_with_a_playbook_and_an_enriched_model(hosted):
    run = hosted.runs[0]
    assert run["status"] == "done", run["error"]
    result = RunResult.model_validate(run["result"])
    assert result.gap_report.termination == "goal_satisfied"
    playbook = GtmStrategy.model_validate(run["strategy"])                         # a valid GtmStrategy on the run row
    assert playbook.segments and playbook.mode == "full" and playbook.content_key
    assert hosted.store.latest_strategy()["content_key"] == playbook.content_key == run["strategy"]["content_key"]
    # the model the run works from is the derived one ENRICHED by the playbook; what is stored is the model as read
    model = ProductModel.model_validate(run["model"])
    stored = ProductModel.model_validate(hosted.store.latest_seller_model(content_key=playbook.content_key))
    assert set(stored.icp.sectors) < set(model.icp.sectors)
    assert "Hållbarhetscontroller" in model.buying_group[0].titles and "Hållbarhetscontroller" not in stored.buying_group[0].titles
    assert any(g.startswith("Playbook question — ") for g in model.gaps_flagged)
    assert not any(g.startswith("Playbook question — ") for g in stored.gaps_flagged)
    # the documents were read: the deck and the PDF as pages, the list as customers — and the site first
    uploads = [u for u in model.pages_read if documents.is_upload_url(u)]
    assert model.pages_read[0] == "https://nordlys.example/" and len(uploads) == 2
    assert uploads == [documents.upload_url(hosted.deck["id"], "nordlys-deck.md"), documents.upload_url(hosted.pdf["id"], ONE_PAGER)]
    assert model.named_customers[:2] == ["Bergslagen Stål AB", "Västkust Pump AB"]
    assert {"Småland Plast AB", "smaland-plast.example", "Kund Ett AB", "kund-ett.example"} <= set(model.named_customers)
    assert {"Småland Plast AB", "smaland-plast.example", "Kund Ett AB"} <= set(run["goal"]["exclusions"])
    assert any("come from your uploaded list" in g for g in model.gaps_flagged)


@pytest.mark.full_spine
def test_the_plain_golden_assertions_still_hold_with_a_playbook_in_front_of_the_search(hosted):
    run = hosted.runs[0]
    result = RunResult.model_validate(run["result"])
    leads = by_company(result)
    assert leads["Hallsta Verkstad AB"].status == "qualifying" and result.leads[0].company.name == "Hallsta Verkstad AB"
    # Dalarna's gunnar@ names no family name, so it is not proven Gunnar's (Q1 item 2): unreachable, as in test_golden
    assert leads["Östgöta Gjuteri AB"].status == "unreachable" and leads["Dalarna Mekan AB"].status == "unreachable"
    assert leads["Värmland Stål AB"].status == "qualifying" and leads["Injektion Verktyg AB"].status == "unreachable"
    rejected = {r.company_name: r for r in result.rejected}
    # the seller's uploaded customer is refused by the search, exactly like a customer the site names
    assert "Småland Plast AB" not in leads and rejected["Småland Plast AB"].reason_code == "excluded_by_seller"
    assert rejected["Bergslagen Stål AB"].reason_code == "excluded_by_seller"
    assert rejected["Some Register Page"].reason_code == "unresolvable_entity"
    assert rejected["Nordic Consult AB"].reason_code == "failed_hard_criterion"
    assert leads["Hallsta Verkstad AB"].person.contact_route.value == "karin.lindqvist@hallsta-verkstad.example"
    assert leads["Injektion Verktyg AB"].person.contact_route is None
    assert "Invented Customer Not On Site AB" not in run["model"]["named_customers"]
    fake = next(v for v in run["model"]["value_props"] if v["claim"] == "Replaces the consultant")
    assert fake["status"] == "inferred" and fake["evidence"] == []
    blob = json.dumps(run["result"], ensure_ascii=False)
    assert "Mallory" not in blob and "evil.example" not in blob and "Spöke" not in blob
    for lead in result.leads:
        assert lead.why_not and lead.routing and lead.confidence.limited_by
        assert all(e.grounded for c in lead.criteria if c.verdict == "pass" for e in c.evidence)


def test_an_approach_cites_a_playbook_fact_and_the_lead_names_its_play(hosted):
    result = RunResult.model_validate(hosted.runs[0]["result"])
    with_draft = [l for l in result.leads if l.approach]
    assert with_draft
    cited = [l for l in with_draft if any(f.startswith(PLAYBOOK_FACT) for f in l.approach.facts_to_mention)]
    assert cited, "no approach cites a playbook fact"
    for lead in cited:
        fact = next(f for f in lead.approach.facts_to_mention if f.startswith(PLAYBOOK_FACT))
        assert "the seller's own words: “" in fact                                  # a GROUNDED pillar, with its proof
        assert "(Phiuto's wording)" in fact                     # …and the theme is not passed off as the seller's claim
        assert any(w.startswith(PLAYBOOK_MATCH) for w in lead.why)
        assert lead.approach.opener and not lead.approach.opener.startswith(PLAYBOOK_FACT)
    matched = [l for l in result.leads if any(w.startswith(PLAYBOOK_MATCH) for w in l.why)]
    assert matched and all(l.why.count(next(w for w in l.why if w.startswith(PLAYBOOK_MATCH))) == 1 for l in matched)


def test_nothing_from_the_person_columns_exists_anywhere_under_the_data_dir(hosted):
    assert hosted.while_open == {}                                                  # databases and their -wal, uploads
    assert residue(hosted.data_dir, PERSON_MARKERS) == {}                           # and after the checkpoint
    # the positive control: the companies from the same list ARE on disk, so the scan reads the right files
    assert residue(hosted.data_dir, ("Kund Ett AB", "kund-ett.example"))
    kept = hosted.store.get_document(hosted.customers["id"], with_text=True)
    assert kept["text"] == "Småland Plast AB\nsmaland-plast.example\nKund Ett AB\nkund-ett.example"
    # the export a workspace owner downloads carries none of it either
    assert not any(m in json.dumps(hosted.store.export_all(), ensure_ascii=False) for m in PERSON_MARKERS)


def test_the_pdf_was_read_once_on_the_key_and_its_original_is_gone(hosted):
    first, second, third = hosted.runs
    assert first["_llm"].meter.lines["doc.transcribe"].calls == 1
    assert "doc.transcribe" in seams(first) and "doc.transcribe" not in seams(second) | seams(third)
    doc = hosted.store.get_document(hosted.pdf["id"], with_text=True)
    assert (doc["status"], doc["provenance"], doc["warnings"]) == ("ready", "model_transcript", [])
    assert doc["text"].startswith("— page 1 —\n") and "run their own production sites" in doc["text"]
    assert not hosted.original.exists() and list((hosted.ws_dir / "uploads").iterdir()) == []
    read = next(e for e in first["events"] if e["message"].startswith("Read 2 of your documents"))
    assert read["data"] == {"documents": 2, "transcribed": 1, "document_ids": [hosted.deck["id"], hosted.pdf["id"]]}
    assert all(e["data"].get("transcribed", 0) == 0 for run in (second, third) for e in run["events"])


def test_a_second_run_reuses_model_and_playbook_for_nothing_and_refresh_derives_again(hosted):
    first, second, third = hosted.runs
    assert second["status"] == third["status"] == "done"
    assert "product.model" in seams(first) and set(STRATEGY_SEAMS) & seams(first)
    assert "product.model" not in seams(second) and not set(STRATEGY_SEAMS) & seams(second)     # reused: €0 for both
    reused = {e["data"]["reused"] for e in second["events"] if "reused" in e["data"]}
    assert reused == {"product_model", "playbook", True}
    assert second["strategy"] == first["strategy"] and second["model"] == first["model"]
    assert second["result"]["total_cost_eur"] < first["result"]["total_cost_eur"]
    strategy_event = next(e for e in second["events"] if e["kind"] == "strategy")
    assert strategy_event["data"]["cost_eur"] == 0.0 and strategy_event["message"].endswith("— reused.")
    # refresh: derived again, stored as new versions; the key is the same because nothing read changed
    assert "product.model" in seams(third) and "strategy.segments" in seams(third)
    assert not any(e["data"].get("reused") for e in third["events"])
    assert next(e for e in third["events"] if e["kind"] == "strategy")["data"]["reused"] is False
    versions = hosted.store.export_all()
    assert [v["content_key"] for v in versions["strategies"]] == [first["strategy"]["content_key"]] * 2
    assert [v["version"] for v in versions["strategies"]] == [1, 2] and len(versions["seller_models"]) == 2
    # each version records what it was read from: deleting one of these documents deletes the version
    read_from = [hosted.deck["id"], hosted.pdf["id"], hosted.customers["id"]]
    assert [v["document_ids"] for v in versions["strategies"] + versions["seller_models"]] == [read_from] * 4
    assert third["strategy"]["content_key"] == first["strategy"]["content_key"]
    assert RunResult.model_validate(third["result"]).gap_report.termination == "goal_satisfied"


def test_every_search_is_localised_and_has_social_hosts_filtered_at_source(hosted):
    for run in hosted.runs:
        seen = [o for o in run["_llm"].search_options_seen if o is not None]
        # the Reddit study's one search is restricted TO reddit.com instead (B5 REVISION 6), and read as links only
        assert seen and all(o.country == "SE" and ("linkedin.com" in o.blocked_domains
                                                   or o.allowed_domains == ["reddit.com"]) for o in seen)
        assert any(o.effort == "medium" for o in seen)                              # the universe search
    specialists = [o for o in hosted.runs[0]["_llm"].search_options_seen if o is not None and o.effort == "low"]
    assert len(specialists) >= 3                                                    # market, rivals, buyers


def test_no_warnings_no_internal_errors_and_no_personal_data_in_the_ledger(hosted):
    for run in hosted.runs:
        assert [e["kind"] for e in run["events"] if e["kind"] in ("warn", "error")] == []
        assert not any(r["stage"] == "internal_error" for r in run["result"]["rejected"])
        assert run["result"]["gap_report"]["termination"] == "goal_satisfied"
        ledger = json.dumps(run["events"], ensure_ascii=False)
        for name in INVENTED_PEOPLE:
            assert name not in ledger
        for marker in (*PERSON_MARKERS, DECK_SENTENCE, "consultant is needed", "nordlys-deck", ONE_PAGER, "upload://", "@"):
            assert marker not in ledger, marker
        assert "Hållbarhetschef" not in ledger


def test_the_ordered_batches_are_consumed_as_in_the_plain_golden_run(hosted, run_engine, store):
    plain, _result = run_engine(n_leads=4)
    llm = hosted.runs[0]["_llm"]
    assert llm._seed_calls == plain["_llm"]._seed_calls                                # the same batches were taken
    assert llm.playbook_angles_answered == 4 and plain["_llm"].playbook_angles_answered == 0
    # the plain run (no extras: the CLI, tests/test_golden.py) pays for no playbook and no PDF, and
    # stores nothing for reuse — its cost is what it was before documents and playbooks existed
    assert plain["strategy"] is None and plain["extras"] == {}
    assert not {s for s in seams(plain) if s.startswith(("strategy.", "doc."))}
    assert store.latest_seller_model() is None and store.latest_strategy() is None
