"""A draft may not say what no verified fact says (docs/PIPELINE-STEP-5-6-7 V4)."""
import random
import time

import pytest

from phiuto.claimcheck import (FILLER, as_checked, check, fold, has_filler, names, number_key, numbers, sentences, supported_text)

FACTS = ["Acme AB hired a Sustainability Manager in March 2026.", "They reported 12 500 tonnes of CO2 and 3,5 % growth.",
         "The seller's customers include Volvo and Scania."]


def test_one_figure_has_one_spelling():
    assert number_key("12 500") == number_key("12.500") == number_key("12,500") == number_key("12 500") == "12500"
    assert number_key("3,5") == number_key("3.5") == number_key("3.50") == "3.5"
    assert number_key("007") == "7" and number_key("0") == "0" and number_key("1.2.3") == "123"
    assert numbers("12 500 tonnes and 3,5 % in 2026, up 40%") == ["12500", "3.5", "2026", "40"]
    assert numbers("") == [] and numbers("no figures here") == []


def test_sentences_split_after_a_stop_but_not_after_an_abbreviation():
    assert sentences("Hej Karin. Acme AB. Their site says so! Is it true? Yes.") == [
        "Hej Karin.", "Acme AB. Their site says so!", "Is it true?", "Yes."]
    assert sentences("Dr. Smith saw it. Then left.") == ["Dr. Smith saw it.", "Then left."]
    assert sentences("") == [] and sentences("   ") == []


def test_names_are_capitalised_words_that_do_not_start_a_sentence_and_acronyms_anywhere():
    assert names("They chose Scania and CSRD tooling in March") == ["scania", "csrd"]
    assert names("Volvo is mentioned first") == []                                   # sentence-initial: not a claim
    assert names("AI helps") == ["ai"] and names("Using AI") == ["ai"]
    assert names("Vi använder Hållbarhetsrapporten", acronyms_only=True) == []


def test_a_figure_not_in_the_cited_facts_removes_its_sentence():
    text = "Acme hired a Sustainability Manager in March 2026. They cut emissions by 47 %. Worth a call."
    kept, removed = supported_text(text, FACTS)
    assert kept == "Acme hired a Sustainability Manager in March 2026. Worth a call." and removed == 1


def test_a_figure_spelled_another_way_is_still_supported():
    assert supported_text("They reported 12.500 tonnes and 3.5% growth.", FACTS) == (
        "They reported 12.500 tonnes and 3.5% growth.", 0)


def test_a_name_no_fact_has_is_removed_in_full_mode_and_allowed_names_pass():
    text = "We saw Acme chose Salesforce last year. Their Karin Syntetsson leads it."
    assert supported_text(text, FACTS, mode="numbers") == (text, 0)
    kept, removed = supported_text(text, FACTS, ["Acme AB", "Karin Syntetsson"], mode="full")
    assert "Salesforce" not in kept and removed == 1 and "Karin Syntetsson" in kept
    kept, removed = supported_text("The seller counts Volvo among customers.", FACTS, mode="full")
    assert removed == 0


def test_german_style_noun_capitals_are_not_names_when_only_acronyms_are_checked():
    kept, removed = supported_text("Wir sehen Ihre Nachhaltigkeitsstrategie bei CSRD.", FACTS, mode="full",
                                   acronyms_only=True)
    assert removed == 1                                                              # CSRD is in no fact
    assert supported_text("Wir sehen Ihre Nachhaltigkeitsstrategie.", FACTS, mode="full", acronyms_only=True)[1] == 0


def test_off_and_empty_change_nothing():
    assert supported_text("A claim of 99 %.", FACTS, mode="off") == ("A claim of 99 %.", 0)
    assert supported_text("", FACTS) == ("", 0) and supported_text("   ", FACTS) == ("   ", 0)
    assert check("", FACTS) == []


def test_filler_is_found_in_english_and_swedish_whatever_the_case_and_spacing():
    assert has_filler("I hope   this finds you well!") and has_filler("Det är en BANBRYTANDE lösning")
    assert has_filler("I hope you\u2019re well.")                                  # a curly apostrophe is an apostrophe
    assert not has_filler("Acme hired a Sustainability Manager.") and not has_filler("", None or "")   # type: ignore[arg-type]
    assert all(isinstance(p, str) and p == p.casefold() for p in FILLER)


@pytest.mark.parametrize("space", ["\u00a0", "\u2009", "\u202f"])
def test_a_figure_grouped_with_a_typographic_space_is_the_same_figure(space):
    said = f"They employ 12{space}500 people."
    assert supported_text(said, ["12 500 people"]) == (said, 0)
    assert supported_text("They employ 12 500 people.", [f"they employ 12{space}500"])[1] == 0


def test_a_space_joins_thousands_only_and_two_facts_never_make_one_figure():
    assert numbers("In 2026 300 joined, then 12 50 more.") == ["2026", "300", "12", "50"]
    assert numbers("1 000 000,5 kr") == ["1000000.5"]
    assert supported_text("We count 12500 of them.", ["They have 12", "500 sites"])[1] == 1


def test_the_month_and_day_of_a_date_vouch_no_count():
    fact = ["Signal (2026-12-05): a new production line."]
    assert supported_text("We help 12 firms like yours.", fact)[1] == 1
    assert supported_text("We help 5 firms like yours.", fact)[1] == 1
    for said in ("Your line was news in 2026.", "Your line was news on 2026-12-05."):
        assert supported_text(said, fact) == (said, 0)


def test_the_two_of_b2b_is_no_figure():
    assert numbers("A B2B and D2C seller with 2 plants and 24/7 support") == ["2", "24", "7"]
    assert as_checked("A B2B supplier.", "We supply factories.") == "A B2B supplier."


def test_a_reading_that_states_a_figure_its_quote_lacks_is_replaced_by_the_quote():
    quote = "Vi investerar 40 miljoner i en ny linje."
    assert as_checked("Investing 40 MSEK in a new line.", quote) == "Investing 40 MSEK in a new line."
    assert as_checked("Raised 900 MSEK from investors.", quote) == quote
    assert as_checked("Raised 900 MSEK from investors.", "") == ""          # no quote: nothing to say instead
    assert as_checked("", quote) == "" and as_checked("A new line.", "") == "A new line."


@pytest.mark.parametrize("seed", range(40))
def test_fuzz_never_raises_never_removes_a_fully_supported_sentence_and_always_removes_a_fresh_figure(seed):
    rng = random.Random(seed)
    words = ["Acme", "hired", "a", "manager", "in", "2026", "12 500", "3,5", "%", "Volvo", "CSRD", "tonnes", "och", "för",
             "Åkesson", ".", "!", "?", "—", "…", "😀", "​", "(", ")", "="]
    facts = [" ".join(rng.choice(words) for _ in range(rng.randint(0, 20))) for _ in range(rng.randint(0, 4))]
    text = " ".join(rng.choice(words) for _ in range(rng.randint(0, 60)))
    for mode in ("numbers", "full"):
        kept, removed = supported_text(text, facts, ["Acme"], mode=mode)
        assert removed >= 0 and len(kept) <= len(text) + 1
    clean = "Acme hired a manager in 2026."
    assert supported_text(clean, ["Acme AB hired a manager in 2026."], ["Acme"], mode="full") == (clean, 0)
    fresh = f"They grew {rng.randint(100_000, 999_999)} units."
    assert supported_text(fresh, ["Acme AB hired a manager in 2026."], mode="numbers")[1] == 1


def test_a_hundred_kilobytes_and_confusables_are_linear_and_safe():
    big = ("Acme hired a manager in 2026 and grew 12 500 tonnes. " * 2000)[:100_000]
    started = time.perf_counter()
    supported_text(big, FACTS, ["Acme"], mode="full")
    assert time.perf_counter() - started < 2.0
    hostile = "1 2 3 4 5 6 7 8 9 " * 5000 + "Ａｃｍｅ ＡＩ ２０２６"
    started = time.perf_counter()
    supported_text(hostile, FACTS, mode="full")
    assert time.perf_counter() - started < 2.0
    assert fold("ÅKESSON") == fold("Åkesson") == "akesson"
