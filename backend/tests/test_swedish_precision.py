"""Swedish precision fixes (docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md,
S0.2). Each one is a defect a verifier confirmed by reading the code on 2026-09-24:

* a registered name that starts "AB …" gave a two-letter same-company anchor that never grounds, so
  every free research page was dropped and the company's signals were lost without a trace;
  "Svenska …" and "Nordic …" gave an anchor nearly every Swedish page carries;
* an organisation number was never checked, so a personnummer or a mistyped number could key C-geo
  and another employer's job ads;
* a head-count the model read off the company's site was later labelled a register fact;
* the persona-title prefilter found "VD" inside "avdelning";
* the funnel counted leads whose criteria could not be tested as having fit them;
* the SNI lookup scanned the whole table.

Every company and person here is invented."""

import asyncio
import sqlite3
from types import SimpleNamespace

from phiuto.context import Ctx
from phiuto.deliver import gap_report
from phiuto.gateway import FetchResult
from phiuto.htmltext import distinctive_words, names_company, valid_orgnr
from phiuto.models import (
    BuyingRole, Company, CriterionResult, GoalSpec, Lead, ModelField, ProductModel, Criterion,
)
from phiuto.people import _people_on_page
from phiuto.qualify import assess_company
from phiuto.registers import RegisterQuery
from phiuto.registers_se import SwedenRegister, _SCHEMA
from phiuto.research import profile_from_hits
from phiuto.llm import SearchHit
from phiuto.schemas import CompanyAssessmentOut, CriterionVerdictOut
from phiuto.seed import Exclusions


# ── organisation numbers ─────────────────────────────────────────────────────

def test_an_organisation_number_is_checked_not_just_counted():
    assert valid_orgnr("402012-5797")            # a well-formed number with its Luhn check digit
    assert valid_orgnr("4020125797")
    assert not valid_orgnr("402012-5798")        # one digit off: the check digit catches it
    assert not valid_orgnr("850230-1230")        # third digit 0: a birth month, i.e. a personnummer (30 February: no one's)
    assert not valid_orgnr("55601257")           # too short
    assert not valid_orgnr("")


def test_a_page_that_prints_an_invalid_number_yields_no_organisation_number():
    from phiuto.htmltext import find_orgnr
    from phiuto.jobs import orgnr_digits
    assert find_orgnr("Fiktivia Pumpar AB · Org.nr 402012-5797") == "402012-5797"
    assert find_orgnr("Fiktivia Pumpar AB · Org.nr 402012-5798") == ""             # the check digit is wrong
    # a personnummer printed under the label (a sole trader's page) is skipped; the next labelled number is used
    assert find_orgnr("Org.nr 850230-1230. Moderbolag: Org.nr 402012-5797") == "402012-5797"
    assert orgnr_digits("402012-5798") == "" and orgnr_digits("402012-5797") == "4020125797"


def test_an_excluded_organisation_number_is_matched_as_a_number_not_as_a_name():
    goal = GoalSpec(statement="", exclusions=["402012-5797", "Kund AB"])
    excl = Exclusions(goal)
    assert excl.hit("Anything AB", "anything.example", orgnr="4020125797")
    assert not excl.hit("Anything AB", "anything.example", orgnr="402012-5797".replace("5797", "5789"))
    assert excl.hit("Kund AB", "kund.example")                  # names still work as before
    assert "4020125797" not in excl.names                       # a number is not a name


# ── the same-company anchor ──────────────────────────────────────────────────

def test_a_legal_form_or_a_word_every_swedish_page_carries_never_identifies_a_company():
    assert distinctive_words("AB Fiktivia Pumpar")[0] == "fiktivia"
    assert distinctive_words("Aktiebolaget Påhittade Verken")[0] == "påhittade"
    assert distinctive_words("Svenska Testmaskiner AB")[0] == "testmaskiner"
    assert distinctive_words("Nordic Provbolaget AB")[0] == "provbolaget"
    assert distinctive_words("Hallsta Verkstad AB")[0] == "hallsta"


def test_a_page_about_an_ab_name_now_grounds_and_a_language_switcher_does_not():
    press = "Fiktivia Pumpar öppnar en ny fabrik i Köping, meddelar bolaget."
    assert names_company("AB Fiktivia Pumpar", "fiktivia.example", press)
    switcher = "Välj språk: Svenska · English. Om oss · Kontakt"
    assert not names_company("Svenska Testmaskiner AB", "testmaskiner.example", switcher)
    # a genitive or a compound still names the company; a word merely containing the anchor does not
    assert names_company("Hallsta Verkstad AB", "hallstaverkstad.example", "Hallstas nya VD tillträder i maj.")
    assert not names_company("Hallsta Verkstad AB", "hallstaverkstad.example", "Vi besökte Västhallstad.")
    # the registrable domain on the page is as good as the name
    assert names_company("AB Svenska", "abs.example", "Läs mer på abs.example")


def test_a_profile_result_must_carry_every_distinctive_word_of_the_employer():
    hit = lambda title: SearchHit(url="https://www.linkedin.com/in/ks-demo", title=title, cited=False)
    other = hit("Karin Syntetsson – Hållbarhetschef – Hallsta Konsult AB | LinkedIn")
    right = hit("Karin Syntetsson – Hållbarhetschef – Hallsta Verkstad AB | LinkedIn")
    assert profile_from_hits([other], "Karin Syntetsson", "Hallsta Verkstad AB") is None
    assert profile_from_hits([right], "Karin Syntetsson", "Hallsta Verkstad AB") is not None
    ab_first = hit("Karin Syntetsson – VD – Fiktivia Pumpar | LinkedIn")
    assert profile_from_hits([ab_first], "Karin Syntetsson", "AB Fiktivia Pumpar") is not None


# ── head-count provenance ────────────────────────────────────────────────────

def served(url: str, html: str) -> FetchResult:
    return FetchResult(url=url, final_url=url, html=html, fetched_at="2026-09-24T00:00:00+00:00")


class _Gateway:
    def __init__(self, pages):
        self.pages, self.calls = pages, 0

    async def fetch(self, url, **_kw):
        self.calls += 1
        return self.pages.get(url) or FetchResult(url=url, final_url=url, outcome="error", detail="not served")


def _assess(settings, company, out, pages):
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="reporting"), category=ModelField(value="software"))
    model.icp.size_min, model.icp.size_max = 50, 250
    goal = GoalSpec(statement="", criteria=[
        Criterion(id="C-size", text="50–250 employees", kind="soft", test_hint="about page")])
    llm = SimpleNamespace(structured=lambda *a, **k: _ret(out),
                          meter=SimpleNamespace(note_free=lambda *a, **k: None))
    gw = _Gateway(pages)
    ctx = Ctx(run_id="r1", s=settings, gw=gw, llm=llm,
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False))
    return asyncio.run(assess_company(ctx, goal, model, company, Exclusions(goal))), gw


async def _ret(value):
    return value


HOME = ("<html><body><main><h1>Fiktivia Pumpar AB</h1><p>Fiktivia Pumpar tillverkar pumpar i Köping. "
        "Vi är 120 anställda och växer.</p><p>"
        + "Vi konstruerar, tillverkar och servar centrifugalpumpar för industri och kommun. " * 4
        + "</p></main></body></html>")


def _out(employees: str, quote: str) -> CompanyAssessmentOut:
    return CompanyAssessmentOut(
        is_operating_company=True, name="Fiktivia Pumpar AB", description="", description_quote="",
        sector="", country="", city="", employees=employees, employees_quote=quote,
        verdicts=[CriterionVerdictOut(criterion_id="C-size", verdict="pass", quote=quote,
                                      source_url="https://fiktivia.example/", reason="stated on the site")])


def test_a_head_count_is_kept_only_when_its_own_quote_carries_the_number(settings):
    company = Company(id="c", name="Fiktivia Pumpar AB", domain="fiktivia.example", website="https://fiktivia.example/")
    pages = {"https://fiktivia.example/": served("https://fiktivia.example/", HOME)}
    kept, _ = _assess(settings, company.model_copy(), _out("120", "Vi är 120 anställda"), pages)
    assert kept.company.employees == "120"
    dropped, _ = _assess(settings, company.model_copy(), _out("250", "Vi är 120 anställda"), pages)
    assert dropped.company.employees == ""


def test_a_head_count_read_off_the_site_is_never_labelled_a_register_fact(settings):
    # a Swedish register hit: the register holds no head-count, so the one on the page is the site's
    company = Company(id="c", name="Fiktivia Pumpar AB", domain="fiktivia.example", website="https://fiktivia.example/",
                      orgnr="402012-5797", register_name="SCB företagsregister", register_url="https://register.example/",
                      register_country="SE")
    pages = {"https://fiktivia.example/": served("https://fiktivia.example/", HOME)}
    assessed, _ = _assess(settings, company, _out("120", "Vi är 120 anställda"), pages)
    size = next(c for c in assessed.criteria if c.criterion_id == "C-size")
    assert all(e.source_kind != "register" for e in size.evidence), size
    assert "on file with" not in size.reason
    assert assessed.company.employees == "120"          # still delivered — as what the site says


# ── the persona-title prefilter ──────────────────────────────────────────────

def test_a_two_letter_persona_title_inside_another_word_does_not_trigger_a_model_call(settings):
    calls = []

    async def structured(*a, **k):
        calls.append(a[0])
        raise AssertionError("the model must not be asked about a page with no title on it")

    llm = SimpleNamespace(structured=structured, meter=SimpleNamespace(note_free=lambda *a, **k: None))
    ctx = Ctx(run_id="r1", s=settings, gw=None, llm=llm,
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False))
    goal = GoalSpec(statement="", persona=[BuyingRole(function="General management", titles=["VD"])])
    company = Company(id="c", name="Fiktivia Pumpar AB", domain="fiktivia.example", website="https://fiktivia.example/")
    page = served("https://fiktivia.example/om", "<html><body><main><p>Vår avdelning i Köping svarar på frågor "
                                                  "om leveranser och reservdelar.</p></main></body></html>")
    assert asyncio.run(_people_on_page(ctx, goal, company, page)) == [] and calls == []


# ── the funnel ───────────────────────────────────────────────────────────────

def test_leads_whose_criteria_could_not_be_tested_are_not_counted_as_fitting():
    def lead(i, status):
        return Lead(id=str(i), status=status, company=Company(id=str(i), name=f"C{i}", domain=f"c{i}.example",
                                                              website=f"https://c{i}.example/"))
    goal = GoalSpec(statement="", n_leads=4)
    leads = [lead(1, "qualifying"), lead(2, "company_only"), lead(3, "undecidable"), lead(4, "undecidable")]
    report = gap_report(goal, leads, [], termination="goal_satisfied", candidates=6, fetched_ok=5)
    fit = next(s for s in report.funnel if s.label == "Fit the criteria")
    assert fit.count == 2
    assert "2" in fit.note


# ── the SNI lookup uses its index ────────────────────────────────────────────

def test_the_sni_class_lookup_uses_the_index_and_finds_the_same_rows(tmp_path):
    db = tmp_path / "register_se.sqlite3"
    con = sqlite3.connect(db)
    con.executescript(_SCHEMA)
    con.executemany("INSERT INTO company VALUES (?,?,?,?)", [("4020125797", "Fiktivia AB", "Köping", "2001-01-01"),
                                                             ("4020125789", "Provet AB", "Arboga", "2002-01-01")])
    con.executemany("INSERT INTO sni VALUES (?,?,?)", [("25530", "4020125797", 1), ("25540", "4020125789", 1),
                                                       ("2553", "4020125789", 2)])
    con.execute("INSERT INTO meta VALUES ('synced_at','2026-09-21')")
    con.commit()
    where, args = SwedenRegister._where(RegisterQuery(country="SE", industry_codes=("25.53",)))
    plan = " ".join(str(r) for r in con.execute(f"EXPLAIN QUERY PLAN SELECT orgnr FROM sni WHERE {where}", args))
    assert "USING INDEX" in plan and "SCAN sni" not in plan, plan
    rows = {r[0] for r in con.execute(f"SELECT DISTINCT orgnr FROM sni WHERE {where}", args)}
    assert rows == {"4020125797", "4020125789"}          # the 5-digit code and the bare 4-digit class
    con.close()


# ── the anchor is what free research actually uses ───────────────────────────

class _Web:
    """A free search tier that returns one press page for any query."""

    def __init__(self, url: str) -> None:
        self.url = url

    async def search(self, query, **_kw):
        from phiuto.websearch import WebResult
        return [WebResult(url=self.url, title="Nyhet", snippet="")]


def test_free_research_keeps_the_press_page_of_a_company_whose_name_starts_with_ab(settings):
    from phiuto.discover import Sources
    from phiuto.research import free_research
    from phiuto.schemas import ResearchOut
    from phiuto.websearch import RunSearch

    press_url = "https://nyheter.example/fiktivia-bygger-ut"
    seen: list[str] = []

    async def structured(seam, system, user, schema, **_kw):
        seen.append(user)
        return ResearchOut(signals=[], person_mentions=[])

    llm = SimpleNamespace(structured=structured, meter=SimpleNamespace(note_free=lambda *a, **k: None))
    pages = {press_url: served(press_url, "<html><body><main><p>Fiktivia Pumpar bygger ut fabriken i Köping "
                                          "och anställer fyrtio personer.</p></main></body></html>")}
    ctx = Ctx(run_id="r1", s=settings, gw=_Gateway(pages), llm=llm,
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False),
              sources=Sources(web=RunSearch(_Web(press_url), cap=10)))
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Operations", titles=["Driftchef"])])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example",
                         offer=ModelField(value="reporting"), category=ModelField(value="software"))
    company = Company(id="c", name="AB Fiktivia Pumpar", domain="fiktivia.example", website="https://fiktivia.example/")
    out = asyncio.run(free_research(ctx, goal, model, company, None))
    assert out is not None
    assert seen and press_url in seen[0], "the press page was dropped before the model saw it"


def test_a_short_or_punctuated_first_word_needs_the_whole_name_not_its_generic_second_word():
    """review 2026-09-24: "IT-Konsult Norr AB" anchored on "konsult" accepted a press page about
    another firm's "Konsulter"; "HR Partner" accepted any page with the word "partner"."""
    assert not names_company("IT-Konsult Norr AB", "itkonsultnorr.example",
                             "Anna Berg är ny försäljningschef på Acme Konsulter i Umeå.")
    assert names_company("IT-Konsult Norr AB", "itkonsultnorr.example", "IT-Konsult Norr anställer tio personer.")
    assert not names_company("HR Partner Sverige AB", "hrpartner.example", "Anna Berg, partner på Acme Advokatbyrå.")
    assert names_company("HR Partner Sverige AB", "hrpartner.example", "HR Partner öppnar kontor i Luleå.")


def test_the_domain_counts_only_as_a_host_not_inside_a_longer_one():
    assert not names_company("Norrsken Mjukvara AB", "mjukvara.se", "Besök bästamjukvara.se för mer.")
    assert names_company("Norrsken Mjukvara AB", "mjukvara.se", "Läs mer på mjukvara.se.")


def test_no_same_company_check_is_left_on_the_first_word_of_the_name():
    """Four checks used ``company.name.split()[0]``; all four now go through names_company."""
    import inspect

    import phiuto.people
    import phiuto.research
    import phiuto.signals
    for module in (phiuto.research, phiuto.signals, phiuto.people):
        assert "name.split()[0]" not in inspect.getsource(module), module.__name__


def test_press_corroboration_for_an_ab_name_is_found(settings):
    from phiuto.models import Evidence, Person
    from phiuto.signals import _corroborate_from_sources
    url = "https://nyheter.example/ny-driftchef"
    pages = {url: served(url, "<html><body><main><p>Karin Syntetsson blir ny driftchef på Fiktivia Pumpar "
                              "i Köping.</p></main></body></html>")}
    ctx = Ctx(run_id="r1", s=settings, gw=_Gateway(pages), llm=SimpleNamespace(meter=None),
              store=SimpleNamespace(add_event=lambda *a, **k: None, is_erased=lambda *a, **k: False))
    owner = Person(id="p", name="Karin Syntetsson", title="Driftchef",
                   evidence=[Evidence(url="https://fiktivia.example/team", quote="Karin Syntetsson — Driftchef",
                                      grounded=True, source_kind="company_site")])
    found = asyncio.run(_corroborate_from_sources(ctx, "AB Fiktivia Pumpar", "fiktivia.example", owner, [url], set()))
    assert found and found[0].url == url


def test_a_head_count_written_with_an_english_thousands_comma_still_matches_its_quote():
    from phiuto.qualify import _figure_in
    assert _figure_in("1200", "We are 1,200 employees across the Nordics")
    assert _figure_in("1 200", "Vi är 1 200 anställda")
    assert not _figure_in("1200", "Vi är 120 anställda")
