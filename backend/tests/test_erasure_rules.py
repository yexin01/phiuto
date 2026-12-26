"""One rule says what names an erased person, whenever it was written.

What was stored before an erasure is searched for the name; what is written after it can only be asked of hashes. The two
once disagreed: "asa.oberg@" went out of a stored result and came back with the next run, and a "case ending" of any four
letters took Anna Lindberg for the erased Anna Lind in both. Every line below is therefore put through both. Everybody and
every company here is invented."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from phiuto import continuation, memory, named
from phiuto import store as store_module
from phiuto.models import Company, Evidence
from phiuto.named import NAME_TOO_SHORT
from phiuto.store import NOT_AN_ADDRESS, Store

FIRM = "firm.example"
SITE = "https://firm.example"

# name → what is about them, and what is about somebody or something else
THEIRS = {
    "Åsa Öberg": [
        "Åsa Öberg, vd", "ÅSA ÖBERGS val", "Öberg, Åsa", "Asa Oberg, CEO", "asa.oberg@firm.example", "aasa.oeberg@firm.example",
        "asaoberg@firm.example", "oberg.asa@firm.example", "https://press.example/ny-vd-asa-oberg",
        "https://linkedin.example/in/asa-oberg-1a2b", "https://linkedin.example/in/%C3%A5sa-%C3%B6berg"],
    # filed without the marks, or with the letters an address has for them
    "Asa Oberg": ["Åsa Öberg, vd", "Öberg, Åsa", "Asa Oberg", "asa.oberg@firm.example", "https://linkedin.example/in/%C3%A5sa-%C3%B6berg"],
    "Hans Mueller": ["Hans Müller", "Hans Mueller", "hans.mueller@firm.example"],
    "Goran Persson": ["Göran Persson svarar", "Kontakta Göran Persson, tel. 070-123 45 67"],
    "Karin Lindqvist": [
        "Lindqvist Karin, styrelseledamot", "karin.lindqvist@firm.example", "karinlindqvist@firm.example", "lindqvist.karin@firm.example",
        "karin.lindqvist2+jobb@firm.example", f"{SITE}/team/lindqvist-karin", f"{SITE}/karinlindqvist.html",
        f"{SITE}/in/karinlindqvist2", f"{SITE}/in/karin-lindqvist2", f"{SITE}/files/karinlindqvist2024.pdf",
        "Kysy Karin Lindqvistilta", "Karin Lindqvistin nimitys", "Karin\u00a0Lindqvist", "Ka\u00adrin Lindqvist"],
    "Søren Møller": ["Soren Moller", "Soeren Moeller", "soeren.moeller@firm.example", "sorenmoller@firm.example"],
    "Matti Virtanen": ["Matti Virtasen mukaan", "Kysy Matti Virtaselta", "Matti Virtanenille"],
    "Juha Salo": ["Juha Salon yritys", "Juha Salolla", "ota yhteyttä Juha Saloon"],
    "Anna-Karin Berg": ["Anna Karin Berg", "Annakarin Berg", "anna-karin.berg@firm.example", "Berg, Anna-Karin"],
    "Sinéad O’Prov": ["Sinéad O'Prov", "Sinead OProv", "sinead.oprov@firm.example",
                      "https://press.example/news/ny-vd-sinead-oprov"],
    "İlker Yılmaz": ["İlker Yılmaz utsedd till VD", "İLKER YILMAZ", "Kontakta İlker Yılmaz", "ilker.yilmaz@firm.example"],
    "J.R. Strand": ["J. R. Strand", "J.R. Strand", "jr.strand@firm.example"],
    "J. K. Provsson": ["J.K. Provsson", "J K Provsson"],
    "Provsson, Kajsa": ["Kajsa Provsson, vd", "Provsson, Kajsa", "kajsa.provsson@firm.example"],      # as a register has it
    "Kajsa Provsson, VD": ["Kajsa Provsson svarar"],
    # letters that are often two for one, in a name that has them as they are
    "Kari Saari": ["https://linkedin.example/in/karisaari-9b1", f"{SITE}/team/karisaari.html", "kari.saari@firm.example"],
    "Ragnhild Provsson Jr.": ["Ragnhild Provsson Jr. svarar", "Ragnhild Provsson Jr svarar"],
    "Bo Ek": ["Bo Eks val", "bo.ek@firm.example", f"{SITE}/team/bo-ek"],
    "Anna Ek": [f"{SITE}/in/annaek1", f"{SITE}/in/anna-ek1"],
    "Kajsa Provsson": [f"{SITE}/files/cv-KajsaProvsson.pdf", f"{SITE}/img/2024_kajsaprovsson.jpg"],
    "李娜": ["首席执行官李娜表示"],
    # one name alone counts as written: with its mark in a text, without it in an address
    "Pär": ["Pär svarar", "par@firm.example"],
    "Li": ["Ask Li today", "li@firm.example", f"{SITE}/team/li"],
}
OTHERS = {
    "Anna Lind": ["Anna Lindberg, vd, 070-123 45 67", "Anna Lindgren", "Anna Lindell", "Anna Lindström", "Anna Linde",
                  "anna.lindberg@firm.example", f"{SITE}/team/anna-lindberg", "Joanna Lind"],
    "Anna Berg": ["Anna Berglund", "Anna Bergman", "Anna Bergh", "annabergman@firm.example", "Anna Åberg", "Anna Maria Berg"],
    # who runs together almost the same is somebody else
    "Anna Åberg": ["Anna Berg, 070-111 22 33", "anna.berg@firm.example"],
    "Anna Åström": ["Anna Ström", "anna.strom@firm.example"],
    "Anna Andersson": ["Ann Andersson, 070-111 22 33", "ann.andersson@firm.example"],
    "Rafał Nowak": ["Rafael Nowak", "rafael.nowak@firm.example"],
    "Michal Berg": ["Michael Berg", "michael.berg@firm.example"],
    "Matti Sari": ["Matti Saari", "matti.saari@firm.example"],
    "Anna Berg-Lind": ["Anna Lind, 070-111 22 33", "anna.lind@firm.example"],
    "Bo Ek": ["bok@firm.example", "kbo@firm.example", "Ekbo Bygg"],
    "An Do": ["we do an audit", "https://press.example/how-to-do-an-audit"],
    "Kari": ["Karin Ek svarar"],
    "Anna-Karin": ["Annakarin svarar"],
    "Jo": ["Jon Aas svarar"],
    "Lars Nord": ["Lars Nordin", "Lars Nordahl"],
    "Per Sand": ["Per Sandin", "Per Sandén"],
    "Per Son": ["en person svarar", "Person i ledningen"],
    "Li Na": ["Lina Berg, vd", "Nordli Navigation"],
    "Bo Lund": ["Bolund Industri", "Anders Bolund"],
    "Karin Lindqvist": ["Anna Lindqvist, Karin Berg", "Karin. Lindqvist Bygg", "k.lindqvist@firm.example"],
    "Matti Virta": ["Matti Virtanen"],
    "Pär": ["ett par skor"],
    "Due": ["vad vill du", "du@firm.example"],
    "Li": ["Li-ion batteries", "lighting", "Marie-Li", f"{SITE}/li-ion-batteries"],
}


@pytest.fixture
def store(tmp_path: Path):
    one = Store(tmp_path / "w.sqlite3")
    yield one
    one.close()


def _write(store: Store, run_id: str, lines: list[str]) -> None:
    store.create_run(run_id, "https://seller.example", {})
    store.update_run(run_id, result_json={"leads": [
        {"id": "l1", "company": {"domain": FIRM, "name": "Firma AB"}, "said": list(lines)}]})
    for line in lines:
        store.add_event(run_id, "info", line, {"domain": FIRM})
        store.add_source(run_id, "hit", lane="web_search", title=line)


def _read(store: Store, run_id: str) -> list[tuple[str, str, str]]:
    """Each line as the result, the ledger and the record of sources hold it."""
    said = store.get_run(run_id)["result"]["leads"][0]["said"]
    events = [e["message"] for e in store.events_after(run_id, 0) if e["kind"] == "info"]
    return list(zip(said, events, [s["title"] for s in store.sources_after(run_id, 0)], strict=True))


@pytest.mark.parametrize("name", sorted({*THEIRS, *OTHERS}))
def test_what_is_written_after_an_erasure_is_treated_as_what_was_stored_before_it(store, name):
    lines = [*THEIRS.get(name, []), *OTHERS.get(name, [])]
    _write(store, "before", lines)
    store.erase_person_report(name, FIRM)
    _write(store, "after", lines)

    wrong = []
    for run_id in ("before", "after"):
        for line, held in zip(lines, _read(store, run_id), strict=True):
            goes = line in THEIRS.get(name, [])
            wrong += [(run_id, line, now) for now in held if (now != line) != goes]
    assert not wrong


@pytest.mark.parametrize(("filed", "recorded"), [
    ("Anna-Karin Berg", "Anna Karin Berg"), ("Åsa Öberg", "Asa Oberg"), ("Asa Oberg", "Åsa Öberg"),
    ("Karin Lindqvist", "Lindqvist Karin"), ("Lindqvist, Karin", "Karin Lindqvist"), ("Bo Ek", "Ek Bo"),
    ("J.R. Strand", "J. R. Strand"),
    # a register gives every given name, and a page a title
    ("Karin Lindqvist", "Karin Maria Lindqvist"), ("Karin Lindqvist", "Eva Karin Maria Lindqvist"),
    ("Karin Lindqvist", "Dr. Karin Lindqvist"), ("Karin Lindqvist", "Lindqvist, Eva Karin")])
def test_the_record_of_the_person_goes_however_it_spells_them(store, filed, recorded):
    """Their title, telephone number and address stayed on the lead, and the report said that nobody was removed."""
    lead = {"id": "l1", "company": {"domain": FIRM, "name": "Firma AB"}, "why": [f"{recorded} leder inköpen."],
            "person": {"name": recorded, "title": "VD", "email": "vd@firm.example", "phone": "+46 70 111 22 33"}}
    press = "https://press.example/nyheter"
    store.create_run("r1", "https://seller.example", {})
    store.update_run("r1", result_json={"leads": [lead]})
    store.add_source("r1", "hit", lane="web_search", url=press, title=f"{recorded} ny VD")      # names no company
    store.put_payload(press, press, 200, "text/html", f"<p>{recorded} blir ny VD</p>")

    report = store.erase_person_report(filed, FIRM)
    store.create_run("r2", "https://seller.example", {})
    store.update_run("r2", result_json={"leads": [lead]})

    assert report["people_removed"] == 1 and report["payloads_purged"] == 1
    assert store.sources_after("r1", 0)[0]["title"] == ""
    for run_id in ("r1", "r2"):
        [left] = store.get_run(run_id)["result"]["leads"]
        assert left["person"] is None and left["why"] == [], run_id


def test_the_neighbour_with_a_longer_surname_keeps_everything(store):
    lead = {"id": "l1", "company": {"domain": FIRM, "name": "Firma AB"}, "why": ["Anna Lindberg leder Firma AB."],
            "person": {"name": "Anna Lindberg", "title": "VD", "email": "anna.lindberg@firm.example"},
            "signals": [{"summary": "Anna Lindberg ny VD", "evidence": [
                {"url": f"{SITE}/nyheter", "quote": "Anna Lindberg, VD, 070-111 22 33"}]}]}
    asked = {"exclusions": ["Anna Lindberg Redovisning AB", "Other AB"]}
    page = "https://press.example/a"
    store.create_run("r1", "https://seller.example", {})
    store.update_run("r1", result_json={"leads": [lead]}, options_json=asked)
    store.put_payload(page, page, 200, "text/html", "<p>Anna Lindberg blir ny VD</p>")

    store.erase_person_report("Anna Lind", FIRM)
    store.create_run("r2", "https://seller.example", {})
    store.update_run("r2", result_json={"leads": [lead]}, options_json=asked)

    for run_id in ("r1", "r2"):
        run = store.get_run(run_id)
        assert run["result"]["leads"] == [lead] and run["options"] == asked, run_id
    assert store.get_payload(page) is not None


def test_a_name_filed_in_one_workspace_is_known_by_its_address_in_another(tmp_path):
    shared: set[str] = set()
    hooks = {"pepper": "p", "is_globally_erased": shared.__contains__, "on_erase": shared.add,
             "globally_erased_among": lambda hashes: {h for h in hashes if h in shared}}
    mine, other = Store(tmp_path / "a.sqlite3", **hooks), Store(tmp_path / "b.sqlite3", **hooks)
    mine.erase_person_report("Åsa Öberg", FIRM)
    _write(other, "r", ["asa.oberg@firm.example", "Asa Oberglund"])
    assert _read(other, "r") == [("[erased on request]", "[erased on request]", ""), ("Asa Oberglund",) * 3]
    assert not other.is_erased("Asa Berg", FIRM)
    assert other.is_erased("Oberg Asa", FIRM)              # a register writes the surname first
    for one in (mine, other):
        one.close()


def test_one_erasure_is_one_entry_and_an_older_one_still_holds(store):
    store.erase_person_report("Karin Lindqvist", FIRM)
    assert len(store._index()) == 2                         # the person, and that somebody was erased at this company

    # filed by a version that hashed the name as it is written
    filed = {"Åsa ÖBERG": "åsa öberg", "Sinéad O’Prov": "sinéad o’prov", "İlker Yılmaz": "i̇lker yılmaz"}
    for name, older in filed.items():
        store.write("INSERT INTO erasure_index(hash,created_at) VALUES(?,'2026-10-01')",
                    (store_module._index_hash(store._pepper, older, "old.example"),))
        assert store.is_erased(name, "old.example") and not store.is_erased(name, "new.example")
        assert store._held(store._index(), named.offered(f"{name} svarar"), "old.example"), name


def test_a_company_found_after_an_erasure_is_noted_without_the_name(store):
    """A search says in its own words how it found a company, and the note went into the table, and the download, whole."""
    store.erase_person_report("Karin Lindqvist", "hallsta.example")
    held = Company(id="c1", name="Hallsta Verkstad AB", domain="hallsta.example", website="https://hallsta.example/",
                   origin_note="Karin Lindqvist appointed VD (found via press.example)",
                   evidence=[Evidence(url="https://press.example/ny-vd-karin-lindqvist",
                                      quote="Karin Lindqvist, VD, karin.lindqvist@hallsta.example")])
    trader = Company(id="c2", name="Karin Lindqvist Bygg", domain="hallsta.example", website="https://hallsta.example/")
    store.create_run("r", "https://seller.example", {})
    continuation._keep(store, "r", [held])
    continuation._keep(store, "r2", [trader])               # the company IS the person: not noted at all

    [row] = store.export_all()["run_candidates"]
    noted = json.loads(row["company_json"])
    assert "lindqvist" not in row["company_json"].casefold() and noted["name"] == "Hallsta Verkstad AB"
    assert noted["origin_note"] == "[erased on request] appointed VD (found via press.example)"

    # and the same record, stored before the erasure, is left as it would have been written after it
    before = Company(**{**held.model_dump(), "domain": "acme.example"})
    continuation._keep(store, "r3", [before])
    store.erase_person_report("Karin Lindqvist", "acme.example")
    [row] = [r for r in store.export_all()["run_candidates"] if r["run_id"] == "r3"]
    assert json.loads(row["company_json"]) == {**noted, "domain": "acme.example"}


def test_a_sole_trader_is_forgotten_whole_on_a_domain_with_a_sharp_s(store):
    key = memory.company_key("karin-strauß.example")
    memory.note_mark(store, key=key, name="Karin Strauß Beratung", run_id="r", mark="won", reason="", event_id=1,
                     ts="2026-12-01T00:00:00+00:00")
    store.erase_person_report("Karin Strauß", "karin-strauß.example")
    assert memory.companies(store) == []


@pytest.mark.parametrize("domain", ["karinstrauß.example", "strauß-karin.example", "karin-strauss-beratung.example"])
def test_a_sole_traders_company_is_known_by_its_domain_alone(store, domain):
    key = memory.company_key(domain)
    memory.note_mark(store, key=key, name="Beratung Süd", run_id="r", mark="won", reason="", event_id=1,
                     ts="2026-12-01T00:00:00+00:00")
    store.erase_person_report("Karin Strauß", domain)
    assert memory.companies(store) == [] and memory.is_erased_find(store, "Beratung Süd", domain)


def test_a_page_full_of_unclosed_tags_is_read_in_a_moment():
    page = "Karin Lindqvist " + "<style " * 20_000 + "<" * 100_000
    started = time.perf_counter()
    assert not named.prints_name(page, ["anna berg"]) and named.prints_name(page, ["karin lindqvist"])
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(("name", "domain", "why"), [
    ("AB", FIRM, NAME_TOO_SHORT), ("vd", FIRM, NAME_TOO_SHORT), ("K", FIRM, NAME_TOO_SHORT),
    ("Karin Lindqvist", "Hallsta Verkstad", NOT_AN_ADDRESS), ("Karin Lindqvist", "hallsta", NOT_AN_ADDRESS),
])
def test_what_would_erase_nobody_or_everybody_is_refused_and_files_nothing(store, name, domain, why):
    with pytest.raises(ValueError) as refused:
        store.erase_person_report(name, domain)
    assert str(refused.value) == why and not store._index()
