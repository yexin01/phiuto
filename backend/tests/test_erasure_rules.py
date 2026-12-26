"""One rule says what names an erased person, whenever it was written.

What was stored before an erasure is searched for the name; what is written after it can only be asked of hashes. The two
once disagreed: "asa.oberg@" went out of a stored result and came back with the next run, and a "case ending" of any four
letters took Anna Lindberg for the erased Anna Lind in both. Every line below is therefore put through both. Everybody and
every company here is invented."""

from __future__ import annotations

import html
import json
import time
from pathlib import Path

import pytest

from phiuto import continuation, memory, named
from phiuto import store as store_module
from phiuto.models import Company, Evidence
from phiuto.named import NAME_NOT_ALONE, NAME_TOO_SHORT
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
    "Annakarin Berg": ["Anna-Karin Berg", "Anna Karin Berg", "anna-karin.berg@firm.example"],
    "Hans Mueller": ["Hans Müller", "Hans Mueller", "hans.mueller@firm.example"],
    "Goran Persson": ["Göran Persson svarar", "Kontakta Göran Persson, tel. 070-123 45 67"],
    "Sean O'Brien": ["Sean O’Brien, CEO", "Sean O\u02bcBrien, CEO", "Sean O`Brien", "Sean O' Brien", "Sean OBrien", "sean.o'brien@firm.example", "sean.o’brien@firm.example", "sean.obrien@firm.example",
                     f"{SITE}/team/sean-o'brien", f"{SITE}/team/sean-o%27brien", f"{SITE}/team/sean-o-brien", "O'Brien, Sean"],
    "Gal·la Puig": ["Gal·la Puig, directora", "Galla Puig", "galla.puig@firm.example"],
    # what a surname begins with may stand apart or not, and a double one is often one word in an address
    "Maria von Ek": ["Maria von Ek", "Ek, Maria von", "maria.vonek@firm.example", "maria.von.ek@firm.example", f"{SITE}/maria-von-ek"],
    "Jan van den Berg": ["Berg, Jan van den", "jan.vandenberg@firm.example", "van den Berg, Jan"],
    "Jan van 't Hof": ["Jan van 't Hof, directeur", "Jan van ’t Hof", "Hof, Jan van 't", "jan.vanthof@firm.example", f"{SITE}/jan-van-t-hof"],
    "Gerrit in 't Veld": ["Gerrit in ’t Veld", "gerrit.intveld@firm.example"],
    # an inner capital is no line's end, and a surname with one may have run into what stands beside it
    "Erik McDonald": ["Erik Mc Donald", "erik.mcdonald@firm.example", "Ny vd: McDonald Erik¹", "Kontakt McDonald ErikVD"],
    "Lars LeBlanc": ["Styrelse: LeBlanc Lars2, VD"],
    "Erik FitzGerald": ["Erik FitzGerald¹", "VDErik FitzGerald", "Erik FitzGerald070-111 22 33", "Erik FitzGeraldVD", "ErikFitzGerald"],
    "Erik AberCrombie": ["VDErik AberCrombie", "Erik AberCrombie¹", "AberCrombie ErikVD"],
    "Anna StClair": ["VDAnna StClair"], "Anna LoBianco": ["Anna LoBianco1"], "Sara AbdelRahman": ["Sara AbdelRahman¹"],
    # a surname that is also a particle, before what is no part of it
    "Minh Le": ["Minh Le¹", "Minh LeVD", "Minh Le070-111 22 33"], "Wei Du": ["Wei Du2, VD"], "Anh Van": ["Anh VanTel: 070"],
    # a mark on the last letter before a figure or a title, composed or not
    "अनीता वर्मा": ["अनीता वर्मा¹", "अनीता वर्मा98765 43210"], "Tuva Kvarnström": ["Tuva Kvarnstro\u0308mVD"],
    "Åke Östby": ["VDA\u030ake O\u0308stby"], "Karin Lindé": ["Karin Linde\u0301¹"],
    # a full stop after an initial or a short form joins; a degree that a name was filed with
    "Chr. Hansson": ["Chr. Hansson svarar"], "Wilh. Bergsson": ["Wilh. Bergsson, vd"], "ஆர். ராஜா": ["ஆர். ராஜா"],
    "med. Kajsa Provsson": ["Dr. med. Kajsa Provsson svarar"],
    "Wei Li": ["Wei Li's team", "Wei Li:n kanssa"],
    "Anna Berg-Lind": ["Anna Berg Lind", "anna.berg-lind@firm.example", "anna.berglind@firm.example"],
    "María García López": ["Maria Garcia Lopez", "maria.garcialopez@firm.example"],
    "Karin Lindqvist": [
        "karin-lindqvist.jpg", "det Karin Lindqvist-ledda bolaget", "Ring d'karin.lindqvist@firm.example",
        "Lindqvist Karin, styrelseledamot", "karin.lindqvist@firm.example", "karinlindqvist@firm.example", "lindqvist.karin@firm.example",
        "karin.lindqvist2+jobb@firm.example", f"{SITE}/team/lindqvist-karin", f"{SITE}/karinlindqvist.html",
        f"{SITE}/in/karinlindqvist2", f"{SITE}/in/karin-lindqvist2", f"{SITE}/files/karinlindqvist2024.pdf",
        "Kysy Karin Lindqvistilta", "Karin Lindqvistin nimitys", "Karin\u00a0Lindqvist", "Ka\u00adrin Lindqvist",
        # words that ran together, and what an account or a hidden address is called
        "Karin Lindqvist1, VD", "Karin Lindqvist¹, VD", "¹Karin Lindqvist", "VDKarin LindqvistCFO", "#KarinLindqvist", "Karin Lindqvist\u200bVD",
        "KarinLindqvist, VD", "InköpschefKarin LindqvistStockholm", "avKarin Lindqvist", "AvKarin Lindqvist", "VdKarin Lindqvist",
        "FotoKarin Lindqvist", "a\x1eKarin Lindqvist",
        "karin.lindqvist (at) firm.example", "@karin_lindqvist", "VD·Karin Lindqvist", "karin83lindqvist@firm.example",
        # a line's end: a list of a board, the cells of a table, a line that was only broken
        "Ny styrelse\n\nLindqvist, Karin ledamot", "Berg, Anna\nLindqvist, Karin\nEk, Bo", "Namn\nLindqvist\nKarin\nLedamot",
        "Kontakta Karin\nLindqvist i dag", "  Lindqvist\n  Karin", "Lindqvist \nKarin ",
        "Namn\nLindqvist\nKarin, ledamot", "  Lindqvist\n  Karin (ordf)", "Lindqvist\nKarin* ledamot", "Lindqvist\nKarin 1", "Lindqvist\nKarin \u2013 ledamot",
        # an address written without "http", an account's name, and a script without case written on to it
        "linkedin.com/in/karinlindqvist", "Se www.firm.example/team/karinlindqvist.", "Följ @karinlindqvist",
        "担当者Karin Lindqvist氏", "マネージャーKarin Lindqvist", "Karin Lindqvistさんが就任"],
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
    "Bo Ek": ["Bo Eks val", "bo.ek@firm.example", f"{SITE}/team/bo-ek", "Bo EkSäljare"],
    # a word without a consonant between one that ends in "s" and one that begins with it
    "Sara Berg": ["Vi ses 12 Sara Berg", "Jonas 070-111 22 33 Sara Berg", "Hos oss 2 Sara BergInköpschef", "Oss e a Sara Berg"],
    "Mary Ann Smith": ["MaryAnn Smith, CFO"], "Stephen James": ["Stephen JamesDirector"],
    "Erik S:son Berg": ["Erik S:son Berg, vd"], "Maria S:t Cyr": ["Maria S:t Cyrs post"],
    "Anna Ek": [f"{SITE}/in/annaek1", f"{SITE}/in/anna-ek1", "La nomination d'Anna Ek", "qu’Anna Ek dirige", "un messaggio all'Anna Ek"],
    "Fred. Olsson": ["Fred. Olsson svarar", "Fred Olsson"],
    "Kajsa Provsson": [f"{SITE}/files/cv-KajsaProvsson.pdf", f"{SITE}/img/2024_kajsaprovsson.jpg"],
    "李娜": ["首席执行官李娜表示", "李 娜"],
    "山田 太郎": ["代表取締役山田太郎", "山田 太郎"],
    "김민수": ["김민수는 대표", "김 민수"],
    # a vowel is a mark on a letter in these: some leave none out, and some always do
    "प्रिया शर्मा": ["निदेशक प्रिया शर्मा", f"{SITE}/team/प्रिया-शर्मा"],
    "கார்த்திக் ராஜா": ["கார்த்திக் ராஜா, இயக்குநர்"],
    "สมชาย ใจดี": ["คุณ สมชาย ใจดี ผู้จัดการ"],
    "דָּוִד לֵוִי": ["דוד לוי מנהל", "דָּוִד לֵוִי מנהל"],
    "Анна Берг": ["Анна Берг, директор", "АННА БЕРГ"],
    # what other scripts write as a hyphen, an apostrophe, and between syllables
    "מיכל בן־חיים": ["מיכל בן־חיים מנהלת", "מיכל בן-חיים"], "ג׳קי לוי": ["ג'קי לוי מנהל"],
    "ジャン゠ポール・デュポン": ["社長 ジャン＝ポール・デュポン"], "བསྟན་འཛིན": ["བསྟན་འཛིན་རྒྱ"],
    # one name alone counts as written: with its mark in a text, without it in an address
    "Pär": ["Pär svarar", "par@firm.example"],
    "Li": ["Ask Li today", "li@firm.example", f"{SITE}/team/li"],
}
OTHERS = {
    "Anna Lind": ["Anna Lindberg, vd, 070-123 45 67", "Anna Lindgren", "Anna Lindell", "Anna Lindström", "Anna Linde",
                  "anna.lindberg@firm.example", f"{SITE}/team/anna-lindberg", "Joanna Lind"],
    "Anna Berg": ["Anna Berglund", "Anna Bergman", "Anna Bergh", "annabergman@firm.example", "Anna Åberg", "Anna Maria Berg"],
    # the same letters, parted elsewhere: somebody else, who once lost their record, their address and their work
    "Erik Åberg": ["Erika Berg, 070-111 22 33", "erika.berg@firm.example", "https://linkedin.example/in/erika-berg"],
    "Erika Berg": ["Erik Åberg", "erik.aberg@firm.example"],
    "Martin Åberg": ["Martina Berg", "martina.berg@firm.example"],
    "Ann Åberg": ["Anna Berg", "anna.berg@firm.example"],
    "Maria Lund": ["Mari Ålund", "mari.alund@firm.example"],
    "Ann Alin": ["Anna Lin", "anna.lin@firm.example"],
    "Anna Berglind": ["Anna Berg-Lind"],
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
    "Karin Lindqvist": ["Anna Lindqvist, Karin Berg", "Karin. Lindqvist Bygg", "k.lindqvist@firm.example",
                        "Anna Lindqvist\nKarin Berg", "Anna LindqvistKarin Berg", "och/eller 24/7 AC/DC",
                        "Anna Lindqvist\nKarin, ledamot", "Lindqvist\nKarin Berg, ledamot", "Lindqvist\nKarin-Maja, ledamot"],
    # no case of a shorter name: two letters before an "n", a given name as it stands, "-sen" after a consonant
    "Wei Li": ["Wei Lin, VD"], "Yi Su": ["Yi Sun is our buyer"], "Anna Paul": ["Anna Paulina Holm"],
    "Maria Anton": ["Maria Antonia Berg"], "Anna Victor": ["Anna Victoria Berg"], "Anna Kari": ["Anna Karin Holm"],
    "Anna Hannen": ["Anna Hansen"],
    # a sentence ends there
    "Karin Lind": ["Ordförande är Bo Lind. Karin Berg är vd.", "anna-karin.lind@firm.example"],
    "Karin Lund": ["Vi bor i Lund. Karin Berg svarar."], "Anders May": ["We met in May. Anders Holm joined."],
    "Sam Nilsson": ["@samnilssonsson"], "Anne Mary": ["Kontakta MaryAnne i dag"], "Marie Ann": ["AnnMarie Holm"],
    # an inner capital that is part of a name, or of a word
    "Ann Smith": ["MaryAnn Smith, 070-111 22 33", "KellyAnn Smith", "RoseAnn Smith", "BrookAnn Smith", "TrishAnn Smith",
                  "SherryAnn Smith", "ShelleyAnn Smith", "CarrieAnn Smith"], "Andre Jordan": ["CEO DeAndre Jordan"],
    "Kader Haddad": ["AbdelKader Haddad"], "Gerald Smith": ["FitzGerald Smith"], "Pierre Martin": ["SaintPierre Martin"],
    "Jo Park": ["BillyJo Park"], "Lee Wong": ["KimberLee Wong"], "Minh Le": ["Minh LeBlanc"],
    "Kenzie Scott": ["MacKenzie Scott"], "Sarah Le": ["Sarah LeBlanc"], "Gerrit Van": ["Gerrit VanDyke"], "Karin": ["AnnaKarin Ek"],
    "Golo Kantin": ["N'Golo Kantin"], "Angelo": ["Luca D'Angelo"], "Ayan Levi": ["Ma'ayan Levi"],
    "राम कुमार": ["रमा कुमार"], "はな さくら": ["ばな さくら"],
    "Matti Virta": ["Matti Virtanen"],
    "Pär": ["ett par skor"],
    "Due": ["vad vill du", "du@firm.example"],
    "Li": ["Li-ion batteries", "lighting", "Marie-Li", "O'Li", f"{SITE}/li-ion-batteries", "LiDAR", "LiFePO4"],
    # one name in a script that has no capitals, inside a longer word
    "علي": ["وعليهم أن يقرروا"], "דן": ["ירדן היא מדינה"], "김민": ["김민수 대표"], "Տեր": ["Տերյան փողոց"],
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


def test_an_address_that_does_not_say_where_a_name_is_parted_counts_for_both(store):
    _write(store, "r", ["erikaberg@firm.example"])
    for name in ("Erik Åberg", "Erika Berg"):
        assert named.without("erikaberg@firm.example", [named.person_name(name)]) == named.ERASED_TEXT, name


@pytest.mark.parametrize(("filed", "written"), [
    ("Asa Oberg", "Åsa Öberg"), ("Åsa Öberg", "Asa Oberg"), ("Hans Mueller", "Hans Müller"), ("Annakarin Berg", "Anna-Karin Berg"),
    ("Karin Lindqvist", "Lindqvist Karin"), ("Sean O'Brien", "Sean O’Brien")])
def test_no_spelling_stays_in_what_is_not_about_the_company(store, filed, written):
    """A playbook, a press page and an event that names no company once kept every spelling but the one that was filed."""
    press, quote = "https://press.example/a", f"{written}, hållbarhetschef, sade det"
    entities = "".join(f"&#{ord(c)};" if not c.isascii() else c for c in quote)
    playbook = {"targeting": [{"text": "Säljer till hållbarhetschefer", "status": "stated", "evidence": [{"url": press, "quote": quote}]}]}
    store.create_run("r", "https://seller.example", {})
    store.update_run("r", strategy_json=playbook)
    store.save_strategy("k", playbook)
    store.add_source("r", "hit", lane="web_search", title=quote, url=press)
    store.add_event("r", "info", quote, {"said": quote})
    store.put_payload(press, press, 200, "text/html", f"<p>{entities}</p>")
    store.put_payload(f"{press}.json", f"{press}.json", 200, "application/json", json.dumps({"labels": [quote]}))

    report = store.erase_person_report(filed, FIRM)

    assert report["payloads_purged"] == 2 and report["versions_rewritten"] == report["sources_blanked"] == 1
    left = [store.get_run("r"), store.latest_strategy("k"), store.sources_after("r", 0), store.events_after("r", 0)]
    assert not named.mentions(named.fold(json.dumps(left, ensure_ascii=False)), [named.person_name(filed)])
    assert store.get_payload(press) is None and store.get_payload(f"{press}.json") is None


def _anyhow(line: str) -> list[tuple[str, bool]]:
    """``line`` as the tables hold it: a value, its JSON and a page. With whether that is a page."""
    entities = "".join(f"&#{ord(c)};" if not c.isascii() else html.escape(c) for c in line)
    return [(line, False), (json.dumps({"said": line}), False), (json.dumps({"said": line}, ensure_ascii=False), False),
            (f"<p>{html.escape(line)}</p>", True), (f"<p>{entities}</p>", True)]


def test_what_is_passed_over_unread_never_held_the_name():
    """Rows are read only where the consonants of the name stand in their order (``named.bones``): a filter on every table,
    so what it misses is erased nowhere."""
    lines = [line for table in (THEIRS, OTHERS) for some in table.values() for line in some]
    found = 0
    for name in {*THEIRS, *OTHERS}:
        folded = named.person_name(name)
        wanted = named.bones([folded])
        for line in lines:
            if named._says(line, [folded]):
                found += 1
                for held, page in _anyhow(line):
                    assert named.may_print(held, wanted) if page else named.may_hold(held, wanted), (name, held)
                    assert named.prints_name(held, [folded]) or not page, (name, held)
    assert found > 150


def test_a_page_that_names_somebody_only_in_its_own_links_is_not_kept():
    for page in ('<a href="/team/karin-lindqvist-1a2b">Vår vd</a>', "<img src=/img/2024_karinlindqvist.jpg>",
                 '<a href="/nyheter/ny-vd-karin-lindqvist">Ny vd</a>', '<meta name="author" content="Lindqvist, Karin">'):
        assert named.prints_name(page, ["karin lindqvist"]), page
    for page in ('<li class="karin">lindqvist</li>', '<a href="/team/karin-lindqvistson">Anna</a>'):
        assert not named.prints_name(page, ["karin lindqvist"]), page


def test_a_page_is_read_past_its_style_sheets_and_its_escapes():
    """What stands between two words of a page and is no word of it: the filter before the rule once read a style sheet, and
    such a page stayed in the cache."""
    sheet = '<style data-emotion="css 2">.css-2{margin:0}</style>'
    in_script = json.dumps(json.dumps({"name": "Karin\nLindqvist", "chair": "Åsa Öberg"}))
    for page, name in ((f"<span>Karin</span>{sheet}<span>Lindqvist</span>", "karin lindqvist"),
                       ("<h2>Karin<!-- --> <!-- -->Lindqvist</h2>", "karin lindqvist"),
                       (f"<script>self.push([1,{in_script}])</script>", "karin lindqvist"),
                       (f"<script>self.push([1,{in_script}])</script>", "åsa öberg")):
        assert named.may_print(page, named.bones([name])) and named.prints_name(page, [name]), page


def test_an_accepted_name_finds_itself_and_no_other_is_accepted():
    """An erasure that can find nothing reports zeros, and the person believes they are gone."""
    for name in {*THEIRS, *OTHERS}:
        assert named.refusal(name) == "", name
        for text in (name, f"Ny chef: {name}, sedan i mars", name.replace(" ", "\u00a0"), name.replace(" ", "\n")):
            made = named.entry(named.person_name(name))
            assert named.mentions(text, [named.person_name(name)]), (name, text)
            assert any(made in named.forms(one) for one in named.offered(text)), (name, text)
    assert named.refusal("አበበ፡ቢቂላ") == NAME_NOT_ALONE           # its words are parted by a mark this rule does not know


@pytest.mark.parametrize(("filed", "recorded"), [
    ("Anna-Karin Berg", "Anna Karin Berg"), ("Åsa Öberg", "Asa Oberg"), ("Asa Oberg", "Åsa Öberg"),
    ("Karin Lindqvist", "Lindqvist Karin"), ("Lindqvist, Karin", "Karin Lindqvist"), ("Bo Ek", "Ek Bo"),
    ("J.R. Strand", "J. R. Strand"),
    # a register gives every given name, and a page a title
    ("Karin Lindqvist", "Karin Maria Lindqvist"), ("Karin Lindqvist", "Eva Karin Maria Lindqvist"),
    ("Karin Lindqvist", "Dr. Karin Lindqvist"), ("Karin Lindqvist", "Lindqvist, Eva Karin"),
    # what ran into the name in the record is cut from it by the rewrite: the record is theirs
    ("Karin Lindqvist", "Karin Lindqvist¹"), ("Karin Lindqvist", "Karin Lindqvist1"), ("Karin Lindqvist", "VDKarin Lindqvist"),
    ("Karin Lindqvist", "Karin LindqvistCFO"), ("Erik FitzGerald", "VDErik FitzGerald")])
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


@pytest.mark.parametrize(("filed", "recorded"), [
    ("Ann Smith", "MaryAnn Smith¹"), ("Ann Smith", "VDRoseAnn Smith"), ("Marco Ferrari", "Marco Ferraris¹"),
    ("Sarah Le", "Sarah LeBlanc¹"), ("Gerrit Dyke", "Gerrit VanDyke¹"), ("Karin Lindqvist", "VDKarin Lindgren")])
def test_the_record_of_somebody_else_is_not_theirs(store, filed, recorded):
    store.erase_person_report(filed, FIRM)
    assert not store.is_erased(recorded, FIRM)


@pytest.mark.parametrize("page", [
    "<tr>\n <td>Lindqvist</td>\n <td>Karin</td>\n</tr>", "<ul>\n\t<li>Lindqvist</li>\n\t<li>Karin</li>\n</ul>",
    "<p>Lindqvist<br>\nKarin</p>", "<tr><td>Lindqvist</td> <td>Karin</td></tr>", "<h1>Karin<br>Lindqvist</h1>",
    "<tr><td>Lindqvist</td><td>Karin (ordf)</td></tr>", "<tr><td>Lindqvist</td><td>Karin<sup>1</sup></td><td>Ledamot</td></tr>",
    "<li>Lindqvist</li><li>Karin, ledamot</li>", "<tr><td>Karin</td><td>Lindqvist</td></tr>", "<b>Karin</b> <i>Lindqvist</i>", "<p>Ledning</p><p>Lindqvist, Karin vd</p>",
    "<p>Se linkedin.com/in/karinlindqvist</p>"])
def test_a_page_keeps_a_name_together_over_the_end_of_a_block(page):
    assert named.may_print(page, named.bones(["karin lindqvist"])) and named.prints_name(page, ["karin lindqvist"])


@pytest.mark.parametrize("page", [
    "<ul><li>Anna Lindqvist</li><li>Karin Berg</li></ul>", "<tr><td>Anna Lindqvist</td><td>Karin Berg</td></tr>",
    "<h3>Anna Lindqvist</h3><p>Karin Berg svarar.</p>", "<div>Anna Lindqvist</div><DIV class=x>Karin Berg</DIV>"])
def test_a_page_that_lists_two_other_people_is_not_taken_for_one(page):
    assert not named.prints_name(page, ["karin lindqvist"])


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


def test_a_page_full_of_unclosed_tags_and_backslashes_is_read_in_a_moment():
    page = "Karin Lindqvist " + "<style " * 20_000 + "<" * 100_000 + "\\" * 300_000
    started = time.process_time()
    assert not named.prints_name(page, ["anna berg"]) and named.prints_name(page, ["karin lindqvist"])
    assert time.process_time() - started < 5


def test_a_name_without_a_consonant_is_looked_for_in_every_text_even_one_without_a_word():
    for text in ("", " ", "—", "&amp;", "%C3%A5", "Åo", "å eå"):
        assert named.without(text, ["åo eå"]) == text and not named.prints_name(text, ["åo eå"]), text
    assert named.without("Fråga Åo Eå om pris", ["åo eå"]) == f"Fråga {named.ERASED_TEXT} om pris"


def test_a_long_text_of_near_misses_is_read_in_a_moment():
    started = time.process_time()
    assert named.mentions("karin " * 150_000 + "lindqvist", ["karin lindqvist"])
    assert named.without("Åsa Öberg och " * 5_000, ["åsa öberg"]).count(named.ERASED_TEXT) == 5_000
    assert not named.mentions("karin. " * 100_000, ["karin lindqvist", "åsa öberg"])
    assert time.process_time() - started < 5


@pytest.mark.parametrize("filed", ["Dr. Karin Lindqvist", "VD Karin Lindqvist", "Karin Lindqvist, VD", "Lindqvist, Karin, VD",
                                   "karin  LINDQVIST", "Karin\u00a0Lindqvist"])
def test_a_title_beside_the_name_is_no_part_of_it(store, filed):
    store.erase_person_report(filed, FIRM)
    assert store.is_erased("Karin Lindqvist", FIRM)


@pytest.mark.parametrize("name", [
    "Karin Lindqvist (VD)", "Karin Lindqvist - VD", "Karin Lindqvist, inköpschef", "Karin Lindqvist <karin.lindqvist@firm.example>",
    "karin.lindqvist@firm.example", "Karin Lindqvist 070-111 22 33", "Karin Lindqvist & Anna Berg", "Karin Lindqvist, Anna Berg",
    "VD: Karin Lindqvist", "Berg Lund, Anna", "karin_lindqvist", "Karin Lindqvist som leder inköpen på Hallsta Verkstad i Stockholm"])
def test_more_than_a_name_is_refused_and_not_reported_as_an_erasure_of_nobody(store, name):
    with pytest.raises(ValueError) as refused:
        store.erase_person_report(name, FIRM)
    assert str(refused.value) == NAME_NOT_ALONE and not store._index()


@pytest.mark.parametrize(("name", "domain", "why"), [
    ("AB", FIRM, NAME_TOO_SHORT), ("vd", FIRM, NAME_TOO_SHORT), ("K", FIRM, NAME_TOO_SHORT),
    ("Karin Lindqvist", "Hallsta Verkstad", NOT_AN_ADDRESS), ("Karin Lindqvist", "hallsta", NOT_AN_ADDRESS),
])
def test_what_would_erase_nobody_or_everybody_is_refused_and_files_nothing(store, name, domain, why):
    with pytest.raises(ValueError) as refused:
        store.erase_person_report(name, domain)
    assert str(refused.value) == why and not store._index()
