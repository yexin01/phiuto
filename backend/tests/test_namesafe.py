"""``namesafe``: what page and model TEXT a visitor's scout may keep (progress Rulings 47 and 62, the founder's "no
person names, profile links or personal quotes") and which candidate may be one person's own business rather than
a company (Ruling 61). Every name here is invented."""

import json

import pytest

from phiuto import namesafe
from phiuto.namesafe import (
    allow_set, has_name, legal_marker, looks_personal, name_tokens, safe_text, safe_url, vouchable,
)

COMPANY = allow_set("Hallsta Verkstad AB", "Nordlys", "Reportly")


def test_a_given_name_beside_a_surname_reads_as_a_name():
    for text in ("Grundare Anna Svensson leder bolaget sedan 1998.",
                 "Erik Berg utsedd till ny CFO",
                 "Kontakta Anna Svensson för offert",
                 "VD Anna Svensson",
                 "founder Jane Doe said"):
        assert has_name(text), text
        assert safe_text(text) == "", text


def test_nordic_and_european_names_in_every_spelling():
    for text in ("Björn Åström är vd", "Søren Ødegård leder salget", "Jürgen Müller, Geschäftsführer",
                 "Ebba von Sydow tar över", "Carl af Ugglas", "Anna-Lena Öberg på inköp",
                 "Élodie Lefèvre", "Liam O'Brien", "Tove McKenzie", "Jan Svensson", "Grace Hopper"):
        assert has_name(text), text


def test_all_caps_headings_count_as_capitalised():
    assert has_name("ANNA SVENSSON, VD")
    assert has_name("Kontakt: ERIK BERG")


def test_a_run_beside_a_role_word_is_a_person_even_with_no_name_on_the_list():
    """Rule (b): two words nobody vouches for, within two words of a role cue, on either side."""
    for text in ("CEO Satya Nadella said", "vd Hultgren Lindmark tillträder", "Hultgren Lindmark, CFO",
                 "Hultgren Lindmark utsedd till styrelseordförande"):
        assert has_name(text), text


def test_title_case_business_text_is_not_a_name():
    """Ruling 62: the capitalised-run shape blanked English headlines whole; a name now needs a given name, a role
    word beside it, or a name the run already knows."""
    for text in ("Company Announces New Expansion Plans", "Nordic Timber Group Opens Plant",
                 "European Union rules apply", "Europe", "Hallsta Verkstad investerar",
                 "Die Produktion Wächst stetig", "Show HN: Acme Reporting Tool", "Martin Engineering Opens Plant",
                 "Oscar Properties Raises Capital", "Senior Snowflake Engineer", "Jan 2026 Report"):
        assert not has_name(text), text


def test_a_job_title_or_a_product_beside_a_role_word_is_not_a_person():
    for text in ("Uses Google Tag Manager", "Hiring a Head of Customer Success", "Hiring a Sustainability Manager",
                 "Hiring a Försäljningschef for Västra Götaland", "Chief Executive Officer and CFO",
                 "Microsoft Partner Network Expands"):
        assert not has_name(text), text


def test_the_companys_own_name_legal_forms_months_and_roles_are_not_names():
    assert not has_name("Hallsta Verkstad AB investerar 40 miljoner i Köping.", COMPANY)
    assert not has_name("Vi rapporterar idag med Reportly.", COMPANY)
    assert not has_name("Published 3 March 2026, on Monday.")
    assert not has_name("CSRD ESRS reporting for the EU")
    assert not has_name("The About page says they have 120 employees.")
    assert not has_name("Vi är ett tillverkande företag i Småland, Sverige.")
    assert not has_name("Is NOT this kind of company: Consultancies and agencies")


def test_the_caller_must_vouch_for_both_words_of_a_name_to_keep_it():
    """A family firm is named after its founder: "Svensson Bygg AB" must not vouch for "Anna Svensson" — and the
    place Victoria does not vouch for "Victoria Lind". Martin & Servera, vouched whole, is a company."""
    firm = allow_set("Svensson Bygg AB")
    assert not has_name("Svensson Bygg AB växer", firm)
    assert has_name("Anna Svensson startade företaget", firm)
    assert has_name("Victoria Lind leder inköp", allow_set("Victoria"))
    assert not has_name("Martin Servera levererar", allow_set("Martin & Servera"))


def test_a_known_name_is_caught_on_its_own_and_through_a_homoglyph():
    known = {"svensson", "anna"}
    assert has_name("Ordern ökar, säger Svensson.", known=known)
    assert not has_name("Ordern ökar, säger Svensson.")           # a lone capitalised word is the documented residual
    assert has_name("Ordern ökar, säger Svеnsson.", known=known)   # a Cyrillic "e", U+0435
    assert not has_name("Ordern ökar, säger Svensson.", COMPANY | {"svensson"}, known)    # unless it is allowed


def test_invisible_and_bidirectional_characters_do_not_hide_a_name():
    bold = "\U0001d400\U0001d427\U0001d427\U0001d41a " \
           "\U0001d412\U0001d42f\U0001d41e\U0001d427\U0001d42c\U0001d42c\U0001d428\U0001d427"       # mathematical bold
    for text in ("‮Anna Svensson‬", "Anna​Svensson", "Anna Svensson", "Anna Sven­sson",
                 "Аnna Svensson", bold):
        assert has_name(text), repr(text)


def test_what_the_rules_cannot_see_is_let_through_and_documented():
    assert not has_name("anna svensson leder bolaget")            # lower case
    assert not has_name("Anna leder bolaget")                     # one capitalised word
    assert not has_name("Hultgren Lindmark leder bolaget")        # not on the list, and no role word beside it


def test_the_words_of_a_card_grid_name_are_kept_without_role_words():
    assert name_tokens("Anna-Lena Öberg") == {"anna", "lena", "oberg"}
    assert name_tokens("VD Björn Åström") == {"bjorn", "astrom"}


def test_a_url_whose_path_carries_a_known_name_or_a_name_slug_keeps_only_its_host():
    known = {"bjorn"}
    assert safe_url("https://branschnytt.example/erik-berg-utsedd-till-ny-cfo?ref=1") == "https://branschnytt.example/"
    assert safe_url("https://industrinytt.example/artiklar/per-ekstrom-om-efterfragan") == "https://industrinytt.example/"
    assert safe_url("https://news.example/2026/bj%C3%B6rn-om-tillvaxt", known) == "https://news.example/"
    for kept in ("https://news.example/artiklar/csrd-for-tillverkare", "https://news.example/bergslagen-vaxer",
                 "https://scandi-group.example/nyheter/new-plant-opens", "https://x.example/om/karin.html"):
        assert safe_url(kept, known) == kept
    # the company's own words, vouched for whole, are no name
    assert safe_url("https://ms.example/martin-servera-rapport", allow=allow_set("Martin & Servera")) == \
        "https://ms.example/martin-servera-rapport"
    assert safe_url("", known) == ""


def test_the_module_is_pure_text():
    """No network and no model: the public serialiser can run the same net again (Ruling 47 d)."""
    source = namesafe.__file__
    text = open(source, encoding="utf-8").read()
    for word in ("import httpx", "import asyncio", "from .llm", "from .store", "from .gateway"):
        assert word not in text, word


def test_a_company_named_with_its_legal_form_is_a_company_and_not_a_name():
    """Another company named in a note or a quote is not a person: up to two words before a legal form are its name.
    What stands beside it is weighed on its own, so a person named right before a company still reads as one."""
    assert not has_name("Resembles Bergslagen Stål AB (found via branschnytt.example)")
    assert not has_name("Vi levererar till Volvo Cars AB och Scania CV AB.")
    assert has_name("Anna Svensson Hallsta Verkstad AB")
    assert has_name("Hallsta Verkstad AB Anna Svensson")


def test_a_name_that_folds_into_another_word_is_still_a_name():
    # folded, "Åsa" is Norway's company form "ASA" and "Pär" the word "par": read with their own letters
    for text in ("Åsa Lindqvist", "Kontakta ÅSA BERG för mer information.", "Ann-Åsa Holm är VD", "Pär Lund",
                 "Dan Persson", "Grundare Örjan Ek"):
        assert has_name(text), text
    assert looks_personal("Åsa Lindqvist Konsult") and looks_personal("Pär Lundgren")
    for text in ("Equinor ASA Stavanger", "Norsk Gjenvinning ASA", "Par Avion", "Ett Par Skor"):
        assert not has_name(text), text
    assert not has_name("Åsa Lindqvist Konsult", namesafe.allow_set("Åsa Lindqvist Konsult"))
    assert namesafe.names_known("Vi frågade Åsa", namesafe.name_tokens("Åsa Berg"))


def test_the_given_name_list_is_ours_and_holds_no_ordinary_word():
    raw = json.loads(namesafe.GIVEN_NAMES_PATH.read_text(encoding="utf-8"))
    assert raw["version"] and "not derived from any third-party dataset" in raw["about"]
    names = {namesafe.fold(n) for group in raw["names"].values() for n in group}
    assert len(names) > 1400
    for word in ("will", "may", "hope", "chase", "grant", "price", "max", "ruby", "odd", "even", "tone", "ask",
                 "company", "group", "plant", "new", "union", "nordic"):
        assert word not in namesafe._GIVEN, word


# ── Ruling 61: one person's own business ─────────────────────────────────────


def test_a_name_or_domain_reads_as_a_persons_and_a_brand_never_does():
    for name, domain in (("Karin Lindqvist Konsult", "karin-lindqvist.se"), ("Karin Lindqvist Konsult AB", ""),
                         ("Acme", "karin-lindqvist.se"), ("karin lindqvist", ""), ("Ebba von Sydow Design", "")):
        assert looks_personal(name, domain), (name, domain)
    for name, domain in (("Pipedrive", "pipedrive.com"), ("Hallsta Verkstad", "hallsta-verkstad.example"),
                         ("Martin & Servera", "martinservera.se"), ("Oscar Properties", "oscarproperties.se"),
                         ("Martin Engineering", "martin-engineering.example"), ("Nordic Consult", "")):
        assert not looks_personal(name, domain), (name, domain)


def test_a_company_states_itself_on_its_own_pages():
    name, domain = "Karin Lindqvist Konsult", "karin-lindqvist.se"
    for page in ("© 2026 Karin Lindqvist Konsult AB · Storgatan 1", "Lindqvist Konsult AB, Västerås",
                 "AB Karin Lindqvist", "Org.nr 556677-8899", "Momsreg.nr SE556677889901",
                 "VAT no: GB123456789", "USt-IdNr.: DE123456789", "Org.nr. 923 609 016", "CVR 12345678",
                 "Handelsregister HRB 12345", "Company number 01234567"):
        assert legal_marker(page, name, domain), page
    for page in ("© 2026 Karin Lindqvist · konsult åt Acme AB", "Jag är konsult, AB-kund sedan 2012",
                 "Org.nr 800101-1234",                                   # a personnummer: a person
                 "Momsreg.nr SE800101123401",                            # a sole trader's VAT number: a person
                 "Ring 070-123 45 67", "", "Uppdrag åt Hallsta Verkstad AB"):
        assert not legal_marker(page, name, domain), page


def test_a_huge_page_is_read_for_its_footer_without_stalling_the_event_loop():
    """legal_marker runs on the event loop every scout shares: a 2.5 MB page is read by its head and its footer."""
    import time
    filler = "Lorem Ipsum Dolor AS sit amet Karin ab. " * 62_500
    started = time.monotonic()
    assert legal_marker(filler + "© 2026 Karin Lindqvist Konsult AB", "Karin Lindqvist Konsult", "karin-lindqvist.se")
    assert time.monotonic() - started < 1.0


def test_a_page_of_legal_forms_costs_the_event_loop_milliseconds():
    """P1 review 2, m-4: every word of a page was folded and judged, so a page of "Oy Oy Oy …" cost about 0.4 s of
    CPU on the event loop every scout shares (0.18 s with the name printed once before 26,000 other words). A page
    that never prints the name is not read for forms now, and each distinct word is judged once. Measured in CPU
    time, so a busy machine does not decide the test. The THREAD's CPU time with the collector held off: in a big test
    process (hundreds of thousands of live objects) one full garbage collection alone is ~0.07 s, and it used to land
    inside the 0.1 s window when this ran after thirteen other files (phiuto-12, 2026-09-30)."""
    import gc
    import time
    for page, marker in (("Oy " * 26_000, False), ("Karin " + "oy " * 26_000, False),
                         ("Karin " + "Oy " * 26_000, True)):
        gc.collect()
        gc.disable()
        try:
            started = time.thread_time()
            assert legal_marker(page, "Karin Lindqvist Konsult", "karin-lindqvist.se") is marker, page[:12]
            spent = time.thread_time() - started
        finally:
            gc.enable()
        assert spent < 0.1, page[:12]


# ── what an ordinary word or a model's sentence may vouch for ────────────────


def test_an_ordinary_word_after_a_given_name_is_no_name_in_a_url_or_a_heading():
    """"Per", "Rut", "Grace" and "Edit" are given names too; the word after them here is an ordinary one — a price
    per user or per month, a tax deduction, a grace period, a button (P1 review 2, m-2 and m-4). A surname after the
    same given name is still a name."""
    for kept in ("https://app.example/pricing/per-user-per-month", "https://byra.example/rut-avdrag-for-foretag",
                 "https://app.example/news/grace-period"):
        assert safe_url(kept) == kept
    for text in ("Edit Profile", "Grace Period Ends Soon", "Pris Per Månad", "Pris Per År", "Pris Per Vecka",
                 "Per Capita Emissions Fall"):
        assert not has_name(text), text
    assert has_name("Per Ekström leder salget") and has_name("Rut Modellsson, VD")
    assert safe_url("https://news.example/rut-modellsson-om-avdrag") == "https://news.example/"


def test_a_sentence_a_model_wrote_vouches_for_its_words_but_never_for_a_given_name():
    """P1 review 2, m-3: the seller's offer and category are sentences a model wrote. "The Anna Svensson method"
    must not vouch for Anna Svensson; the sentence's other words vouch as before. A NAME the caller vouches for —
    the company's, the seller's, a competitor's — goes through ``allow_set`` whole."""
    words = vouchable("The Anna Svensson method: ESG reporting for manufacturers", "Sustainability software")
    assert {"svensson", "method", "manufacturers", "software"} <= words and "anna" not in words
    assert not has_name("Grundare Anna Svensson leder bolaget", allow_set("The Anna Svensson method"))
    assert has_name("Grundare Anna Svensson leder bolaget", words)
    assert not has_name("ESG Reporting Method For Manufacturers", words)
    assert vouchable("Anna-Lena Öberg") == frozenset({"oberg"}) and vouchable("") == frozenset()


# ── B2 review privacy-02 and privacy-03 (2026-09-29) ─────────────────────────


@pytest.mark.parametrize("text", [
    "Anna\nSvensson", "Anna\nSvensson\nHallbarhetschef", "Hallbarhetschef\nAnna\nSvensson", "CEO\nSatya\nNadella",
    "Kontakta Anna\r\nSvensson", "Anna Svensson", "Anna\u0085Svensson", "Anna\n\n Svensson", "Grundare\tAnna\nSvensson",
    "ERIK\nBERG",
])
def test_a_name_split_across_a_line_break_is_still_a_name(text):
    """``htmltext.extract`` writes ``<br>``, ``<td>`` and ``<p>`` as line breaks, so a first-name cell and a last-name cell
    read "Anna\\nSvensson" — one person to a reader, two one-word runs to a rule that joins words across spaces only."""
    assert namesafe.has_name(text) is True and namesafe.safe_text(text) == ""


@pytest.mark.parametrize("text", [
    "Nordic Timber\nGroup Opens Plant", "Hallsta Verkstad\nAB\nGjutgods", "Om oss\nKontakt\nKarriär", "Produkter\nTjänster\nPriser",
    "ESG\nReporting\nSoftware",
])
def test_a_heading_list_is_not_a_name_because_its_lines_are_capitalised(text):
    assert namesafe.has_name(text) is False


def test_the_line_break_reading_never_changes_what_the_company_or_person_decision_reads():
    """Ruling 61's ``looks_personal`` shares ``_SPACE`` with rule (a): the flat read lives in ``has_name`` alone, so a name
    and a legal form on two lines is judged as before."""
    assert namesafe.looks_personal("Anna\nSvensson Konsult") is False
    assert namesafe.looks_personal("Anna Svensson Konsult") is True


def test_a_reading_with_the_breaks_closed_only_adds_names_it_never_removes_one():
    for text in ("Grundare Anna Svensson leder bolaget", "Erik Berg appointed CFO", "CEO Satya Nadella", "Anna Svensson, VD"):
        assert namesafe.has_name(text) is True
        assert namesafe.has_name(text.replace(" ", "\n")) is True, text


def test_a_firms_name_vouches_for_its_words_only_up_to_four_of_them():
    """privacy-03: one model-written "name" of common given names and surnames switched the filter off for every lead.
    A family firm is two or three words; a list of twenty is not a firm."""
    assert namesafe.firm_set("Martin Servera") == namesafe.allow_set("Martin Servera")
    assert namesafe.firm_set("Svensson & Lind Bygg") == namesafe.allow_set("Svensson & Lind Bygg")
    assert namesafe.firm_set("Anna Erik Per Lina Svensson Berg Ekstrom Holm") == frozenset()
    assert namesafe.firm_set("Martin Servera", "Anna Erik Per Lina Svensson Berg") == namesafe.allow_set("Martin Servera")
    assert namesafe.firm_set() == frozenset() and namesafe.firm_set("", "  ") == frozenset()


def test_what_a_model_wrote_about_the_market_never_vouches_for_a_given_name():
    """``vouchable`` is the rule for sentences a model wrote (offer, category, and since privacy-03 the ICP lists too)."""
    vouched = namesafe.vouchable("Anna Erik Svensson Berg", "manufacturing")
    assert "manufacturing" in vouched and "anna" not in vouched and "erik" not in vouched
    assert namesafe.has_name("Grundare Anna Svensson leder bolaget", vouched) is True


# ── final review C1 (2026-09-30): a name is read the way a reader reads it ──────────────────────────────────────

_INVISIBLE = {"zwsp": "​", "word joiner": "⁠", "bom": "﻿", "zwnj": "‌", "zwj": "‍", "soft hyphen": "­",
              "lrm": "‎", "rlm": "‏", "cgj": "͏", "hangul filler": "ㅤ", "mongolian vs": "᠎", "alm": "؜",
              "vs16": "️", "tag": "\U000e0041", "bidi isolate": "⁦", "null": "\x00", "bell": "\x07"}
_STRONG = {"Anders-Karlsson", "AndersKarlsson", "Anders_Karlsson", "Anders.Karlsson", "Anders*Karlsson", "Anders2Karlsson",
           "A n d e r s  K a r l s s o n", "A n d e r s K a r l s s o n", "A.n.d.e.r.s K.a.r.l.s.s.o.n", "A-N-D-E-R-S K-A-R-L-S-S-O-N",
           "Anders&nbsp;Karlsson", "And&#8203;ers Karl&#8203;sson", "Anders%20Karlsson", "Anders ​Karlsson",
           "‮nossralK srednA‬", "ᴀnders ᴋᴀrlsson", "Ⓐnders Ⓚarlsson", "Ａnders Ｋarlsson",
           "Anders​Karlsson", "Anders Karl​sson", "And​ers Karlsson"}


@pytest.mark.parametrize("variant", sorted(_STRONG))
def test_a_name_written_to_evade_a_regular_expression_is_still_a_name(variant):
    """Every spelling below is "Anders Karlsson" to a reader: withheld whole, beside a role or on its own."""
    allow = allow_set("Fiktivia Mjukvara AB")
    for text in (variant, f"Data Engineer {variant}", f"{variant} joins Fiktivia as CFO", f"Kontakta {variant}."):
        assert namesafe.has_name(text, allow) is True, text
        assert namesafe.safe_text(text, allow) == "", text


@pytest.mark.parametrize("name", sorted(_INVISIBLE))
def test_an_invisible_character_where_a_space_belongs_or_inside_a_word_hides_no_name(name):
    ch = _INVISIBLE[name]
    for text in (f"Data Engineer Anders{ch}Karlsson", f"Data Engineer And{ch}ers Karl{ch}sson", f"Data Engineer Anders {ch}Karlsson",
                 f"CFO Anders{ch} Karlsson", f"Data Engineer ANDERS{ch}KARLSSON"):      # all capitals: only the "space" reading sees two words
        assert namesafe.has_name(text) is True, (name, text)


def test_a_known_name_is_found_however_it_is_spelled():
    known = {"karlsson"}
    for text in ("Karl​sson", "Anders_Karlsson", "Kaffe Karlsson", "&#75;arlsson", "A n d e r s  K a r l s s o n"):
        assert namesafe.names_known(text, known) is True, text
    assert namesafe.names_known("Kaffe Lars", known) is False


@pytest.mark.parametrize("text", [
    # words that read as two only after the readings put them apart, and are one company, product or constant
    "OpenAI's API reference", "The OpenAI Responses API", "HubSpot Sales-Ops Manager", "Data-driven Sales Management",
    "Real-time Analytics Platform", "Mark-up on hardware", "Co-founder and Head of Growth", "State-of-the-art plant",
    "PHIUTO_RUNS_PER_DAY is 20", "MARK_SIZE = 12", "Last-Event-ID partner header", "hasDeleteToken owner", "e-commerce Sweden",
    "LinkedIn and GitHub", "PowerPoint deck", "Q A B C", "U.S.A and E.U.", "B2B SaaS", "COVID-19 Vaccine", "Web3 Foundation",
    "Nordic Timber Group Opens Plant", "Company Announces New Expansion Plans", "Skickas 2026-09-29 kl 10.15",
])
def test_a_reading_that_puts_words_apart_does_not_turn_a_company_or_a_constant_into_a_person(text):
    assert namesafe.has_name(text) is False, text
    assert namesafe.safe_text(text) == text


def test_a_given_name_written_onto_an_acronym_is_one_word_not_a_person():
    """A lower-to-upper change splits a word only before a CAPITALISED word: "AnnaXYZ" is a product, "AnnaSvensson" a person."""
    assert namesafe.has_name("AnnaXYZ Group") is False and namesafe.has_name("Anna_XYZ Group") is False
    assert namesafe.has_name("AnnaSvensson") is True and namesafe.has_name("Anna_Svensson") is True


def test_a_name_the_caller_vouches_for_is_still_vouched_when_it_is_written_with_a_separator():
    allow = allow_set("Martin Servera")
    for text in ("Martin-Servera", "Martin_Servera", "MartinServera", "M a r t i n  S e r v e r a", "Martin​Servera"):
        assert namesafe.has_name(text, allow) is False, text
        assert namesafe.has_name(text) is True, text


def test_a_spread_reading_is_read_for_a_given_name_beside_a_surname_never_for_a_role_cue():
    """Rule (b) on a reading that holds words the text does not ("Last-Event-ID", "hasDeleteToken") read a header or an
    identifier beside "partner" or "owner" as a person. The plain reading is read for both rules as before."""
    assert namesafe.has_name("Partner Zorblax Quimby") is True                     # plain: two unknown words beside a cue
    assert namesafe.has_name("Partner Zorblax-Quimby") is False                   # documented residual: an unlisted name, spread
    assert namesafe.has_name("Partner Anders-Karlsson") is True                   # a given name beside a surname, spread


def test_the_readings_only_add_names_they_never_remove_one():
    for text in ("Grundare Anna Svensson leder bolaget", "Erik Berg appointed CFO", "CEO Satya Nadella", "Anna Svensson, VD",
                 "ERIK BERG", "Ebba von Sydow", "Anna\nSvensson"):
        assert namesafe.has_name(text) is True, text


def test_a_reddit_profile_subreddit_is_a_person_and_its_neighbour_is_not():
    assert namesafe.safe_url("https://www.reddit.com/r/u_annas/comments/x/") == "https://www.reddit.com/"
    assert namesafe.safe_url("https://www.reddit.com/r/sweden/comments/x/") == "https://www.reddit.com/r/sweden/comments/x/"


@pytest.mark.parametrize("firm", ["MarkLogic", "HubSpot", "Karl-Marx-Allee", "Sophia-Antipolis", "PowerBI Nordic"])
def test_a_firm_the_caller_vouches_for_is_not_withheld_because_it_is_written_as_one_word(firm):
    """``_spread`` reads "MarkLogic" as "Mark Logic": vouching for the firm vouches for its pieces, or it would be withheld."""
    allow = allow_set(firm)
    assert namesafe.has_name(firm, allow) is False and namesafe.safe_text(f"{firm} raises funding", allow) != ""
    assert allow_set("MarkLogic") >= {"marklogic", "mark", "logic"}
    assert namesafe.has_name("MarkLogic") is True                       # unvouched: a given name beside a word that could be a surname
    assert namesafe.has_name("Mark Svensson", allow_set("MarkLogic")) is True     # one vouched word is not enough


def test_an_override_written_as_an_escape_still_draws_the_name_back_to_front():
    assert namesafe.has_name("Data Engineer &#8238;nossralK srednA") is True
    assert namesafe.has_name("Data Engineer &#x202E;nossralK srednA&#x202C;") is True


def test_a_url_hides_no_name_or_address_behind_a_second_escape_or_a_case_change():
    assert namesafe.safe_url("https://acme.example/staff/anna%2540fiktivia.se") == "https://acme.example/"
    assert namesafe.safe_url("https://acme.example/OurTeam/AndersKarlsson") == "https://acme.example/"
    assert namesafe.safe_url("https://acme.example/team/anders%252Dkarlsson") == "https://acme.example/"
    assert namesafe.safe_url("https://acme.example/om-oss/HubSpotIntegration") == "https://acme.example/om-oss/HubSpotIntegration"


def test_the_fold_cache_never_keeps_a_long_token():
    """A word folded is remembered (it is a name's, a few characters); a stranger's token of 100 000 characters is not, or
    65 000 of them would hold gigabytes."""
    before = namesafe._fold_short.cache_info().currsize
    for n in range(50):
        namesafe.fold("x" * (100_000 + n))
        namesafe.fold("Åström")
    assert namesafe._fold_short.cache_info().currsize <= before + 1
    assert namesafe.fold("Åström") == "astrom" and namesafe.fold("ÅSTRÖM" * 20) == "astrom" * 20


@pytest.mark.parametrize("text", [
    "Karin Lindqvist SE", "© 2026 Karin Lindqvist SE", "Karin Lindqvist SE800101123401", "Karin Lindqvist SE 8001011234 01",
    "Karin Lindqvist, SE-114 34 Stockholm", "SE Hallsta Verkstad", "Hallsta Verkstad SE800101123401",
])
def test_a_bare_se_is_a_legal_form_only_after_a_name_that_is_no_persons_and_with_no_number_fastened_to_it(text):
    """K1 review (v1): "SE" is Sweden as much as Societas Europaea. A person-shaped reading followed by it, or by a
    personnummer-shaped "VAT number", must not become a company's name in a visitor's scout (``qualify._may_rename``)."""
    assert looks_personal(text) or "Hallsta" in text
    assert not legal_marker(text, text), text


@pytest.mark.parametrize("text", [
    "Volvo SE", "Nordic Timber SE", "© 2026 Hallsta Verkstad SE", "Karin Lindqvist SE556677889901",
    "Karin Lindqvist AB", "Karin Lindqvist Konsult AB",
])
def test_a_company_with_the_form_se_or_a_checked_number_is_still_a_company(text):
    assert legal_marker(text, text), text


def test_credentials_in_an_address_are_dropped_not_kept():
    from phiuto.namesafe import safe_url
    assert safe_url("https://user:pw@acme.se/about") == "https://acme.se/about"
    assert safe_url("https://user@acme.se:8443/x?y=1") == "https://acme.se:8443/x?y=1"
    assert safe_url("https://acme.se/about") == "https://acme.se/about"


def test_the_directory_form_surname_comma_given_is_a_name_and_a_product_list_is_not():
    """name-01 rule (d): read across a comma, after a word that ends like a Nordic family name, before a given name."""
    for text in ("Svensson, Anna", "Contact: Lindqvist, Maria (CFO)", "Berg, Erik"):
        assert namesafe.has_name(text), text
    for text in ("Supabase/Fly, Claude via AWS Bedrock", "Galley, Mark, Tick", "Stockholm, Anna", "Berlin, Germany",
                 "Acme AB, Sweden", "Oslo, Norway, Denmark", "Svensson, Anna Bygg AB vouched"):
        if "vouched" in text:
            assert not namesafe.has_name(text, allow=namesafe.allow_set("Svensson", "Anna")), text
        else:
            assert not namesafe.has_name(text), text


@pytest.mark.parametrize("url", ["https://u:pw@acme.se:99999/", "https://u:pw@acme.se:abc/x", "https://u:pw@[::1]:99999/"])
def test_credentials_go_even_when_the_port_is_junk(url):
    out = namesafe.safe_url(url)
    assert "pw" not in out and "u:" not in out


def test_a_shortened_surname_or_a_leading_initial_is_a_name_and_a_heading_is_not():
    """name-01 rule (e): "Anna S." and "A. Svensson" (a surname-ending word after the initial); not "Phase A. Intro"."""
    for text in ("Anna S.", "Contact: Erik L. for details", "A. Svensson", "A. Svensson, CFO", "Anna S. Lindqvist"):
        assert namesafe.has_name(text), text
    for text in ("Phase A. Intro", "Section A. Overview", "Option B. Costs", "Anna S", "Plan A and plan B",
                 "Acme AB. Sweden"):
        assert not namesafe.has_name(text), text
    assert not namesafe.has_name("A. Svensson", allow=namesafe.allow_set("Svensson"))      # a vouched firm word


@pytest.mark.parametrize("url", [
    "https://acme.se]/staff/anna.svensson@gmail.com", "https://[acme.se]/erik-berg-utsedd-till-ny-cfo",
    "https://anna.svensson:hemligt@acme.se]/", "https://acme.se／anna-svensson/070-123 45 67",  # guard:allow-secret (a fixture URL, not a credential)
    "https://linkedin.com／in/asvensson", "https://acme.se] Kontakta Anna Svensson, anna.svensson@gmail.com, 070-123 45 67",
])
def test_an_address_urlsplit_cannot_read_is_withheld_not_kept_whole(url):
    """Review 2026-10-06: ``safe_url`` handed back whole what ``urlsplit`` refused to read, so a malformed address carried a
    name, a mailbox, a phone number or a login past it (``publicview._host_only`` already failed closed)."""
    assert namesafe.safe_url(url) == ""


def test_a_persons_page_hides_behind_no_percent_escape_in_its_path():
    assert namesafe.safe_url("https://linkedin.com/%69n/asvensson") == "https://linkedin.com/"
    assert namesafe.safe_url("https://www.reddit.com/%75ser/annas/") == "https://www.reddit.com/"
    assert namesafe.safe_url("https://uk.linkedin.com/company/fiktivia-uk/") == "https://uk.linkedin.com/company/fiktivia-uk/"


@pytest.mark.parametrize("text", [
    "Telefonaktiebolaget L. M. Ericsson", "Telefonaktiebolaget L.M. Ericsson", "A. Ahlström Oy", "A. Svensson AB levererar",
    "Partners: Atlas Copco, Ericsson, Oscar Properties", "Kunder: Volvo, Ericsson, Oscar Properties och Scania",
])
def test_a_company_written_with_initials_or_listed_among_others_is_not_a_person(text):
    """Review 2026-10-06: rules (d) and (e) withheld company references the net kept before them — a founder's initials in
    a registered name, an initial before a legal form, and a customer wall in which one company ends like a family name
    and the next starts like a given name (a public offer that listed them lost its whole text)."""
    assert not namesafe.has_name(text), text
    assert namesafe.safe_text(text) == text


@pytest.mark.parametrize("text", [
    "Svensson, Anna", "Contact: Lindqvist, Maria (CFO)", "Ericsson, Oscar", "Svensson, Anna; Berg, Erik; Lund, Eva",
    "Deltagare: Svensson, Anna, Berg, Erik", "As Svensson, Anna, and the board said", "A. Svensson", "A. Svensson, CFO",
    "Kontakta A. Svensson as soon as possible", "Anna S. och L. Berg", "Stockholm, Lund, Mark", "Volvo, Ericsson, Oscar",
    "Lindqvist, Maria Group CFO", "Svensson, Anna Karin", "A. Svensson as a consultant",
])
def test_the_directory_form_and_an_initial_still_name_a_person_beside_those_exemptions(text):
    """The KEPT decision above ``_SURNAME_ENDINGS`` stands: what comes BEFORE a directory pair never excuses it."""
    assert namesafe.has_name(text), text


def test_what_the_exemptions_for_companies_let_through_is_documented():
    # a given name before a word that names a firm (not a department, review 2026-10-07) opens a firm's name, as rule (a)
    # reads "Oscar Properties"; two initials are a firm's only after a word that opens one ("Telefonaktiebolaget L. M.")
    for text in ("Svensson, Anna Consulting", "Hedlund, Oskar Holding", "Engström, Nils Group", "Ström, Lina Bygg"):
        assert not has_name(text), text
    assert has_name("Kontakta A. B. Svensson") and not has_name("Telefonaktiebolaget A. B. Svensson")
