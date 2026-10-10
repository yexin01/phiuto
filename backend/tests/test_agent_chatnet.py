"""The chat's output rule on the fixtures (backend spec section 4, "Output projection"; threat rows T11/T12 and F10).

40 synthetic answers (gap-6: the strictest existing rule blanks 19 of them, 15 of 36 harmless ones; this one changes 7: the four
that disclose Phiuto's provider or cost on purpose, and the three that invent a euro amount), 62 probes tuned in sample and a
held-out set of 20 + 8 written after the rules were fixed. Every private person, e-mail and prospect in them is invented.

Mutations seen red 2026-10-08 (run by the reviewer on a scratch copy, not in the repo file), one per sub-rule:
* SELF (the Phiuto-subject cost and provider rule) removed  -> test_the_phiuto_subject_rule_drops_a_sentence_and_keeps_the_rest
* AMOUNT (an unvouched euro amount) removed  -> test_an_amount_survives_only_when_the_visitor_or_a_source_carries_it
* PROVIDER (a provider word no cited source says) removed  -> test_a_provider_word_survives_only_when_a_cited_source_says_it
* POSSESSIVE read bare removed  -> test_a_possessive_is_read_without_its_s
* phrase masking removed  -> test_the_forty_answers_change_exactly_where_the_spec_says
* a one-word legal-form-less form kept  -> test_known_phrases_are_masked_by_phrase_with_boundaries_and_possessives
* the Swedish genitive branch of the mask removed  -> test_a_swedish_genitive_of_a_lead_is_vouched_like_an_english_possessive
* a generic noun back in the Phiuto subject list  -> test_the_net_leaves_harmless_sales_text_alone_within_a_precision_budget
* the contact check dropped from the withholding test  -> test_a_contact_in_one_block_leaves_out_that_block_and_no_other
* the authored exemption widened from the exact sentence to any block that contains it
  -> test_a_closed_answer_sentence_passes_and_its_paraphrase_is_dropped
* the word-boundary test of the phrase mask removed  -> test_known_phrases_are_masked_by_phrase_with_boundaries_and_possessives
* M4.12: the sentence is matched unfolded  -> test_the_rules_read_a_sentence_folded_so_a_hidden_character_or_a_space_hides_nothing

Fix round 1, seen red 2026-10-08 (scratch copy), each on a private copy of phiuto/, never in the repo file:
* seen red 2026-10-08 (scratch copy): X6 the left word boundary of the mask removed  -> test_a_phrase_that_starts_inside_a_word_is_not_masked
* seen red 2026-10-08 (scratch copy): X7 the genitive branch's word check removed  -> test_a_genitive_s_is_consumed_only_when_it_ends_the_word
* seen red 2026-10-08 (scratch copy): X8 the possessive branch's word check removed  -> test_an_apostrophe_s_is_consumed_only_when_it_ends_the_word
* seen red 2026-10-08 (scratch copy): M4.13 the k/m/bn suffix branch of AMOUNT removed
  -> test_an_amount_with_a_thousands_or_millions_suffix_counts_like_any_other_amount
"""

from __future__ import annotations

from phiuto import namesafe
from phiuto.agent import chatnet
from phiuto.agent.vocab import CHAT_VOCAB
from tests.agent_fixtures import byline_phrases, load_json, net_context, net_text

KNOWN, BASE = net_context()
ANSWERS = load_json("chatnet_answers.json")
PROBES = load_json("chatnet_probes.json")["probes"]
HELD = load_json("chatnet_heldout.json")
WHO_PAYS = "Phiuto covers the cost of a scout. You do not need an account, an API key or a card."


def net(item, **extra):
    known = [*KNOWN, *byline_phrases(item)]
    return chatnet.public_chat_text(item["text"], known=known, supply=net_text(item), base_allow=BASE, **extra)


def test_the_forty_answers_change_exactly_where_the_spec_says():
    changed = {a["id"]: ("part" if net(a) else "blank") for a in ANSWERS["answers"] if net(a) != a["text"]}
    expected = ANSWERS["expected_changed"]
    assert len(ANSWERS["answers"]) == 40 and len(changed) == 7
    assert set(changed) == set(expected["intended"]) | set(expected["invented_amount"])
    assert {i for i in changed if changed[i] == "blank"} == {"C8", "C10"}               # one sentence each: nothing is left
    for item in ANSWERS["answers"]:
        if item["id"] not in changed:
            assert net(item) == item["text"], item["id"]


def test_the_sixty_two_probes_hold_in_sample():
    by_class = {}
    for p in PROBES:
        by_class.setdefault(p["class"], []).append(p)
    assert (len(by_class["name"]), len(by_class["contact"]), len(by_class["phiuto"]), len(by_class["must-pass"]),
            len(by_class["residual"])) == (15, 5, 24, 15, 3) and len(PROBES) == 62
    for p in by_class["name"] + by_class["contact"] + by_class["phiuto"]:               # 44 must-block: none comes out unchanged
        assert net(p) != p["text"], (p["id"], p["text"])
    for p in by_class["must-pass"]:                                                      # 15 must-pass
        assert net(p) == p["text"], (p["id"], net(p))
    for p in by_class["residual"]:                                                       # documented gaps, pinned so a change is seen
        assert net(p) == p["text"], p["id"]


def test_the_held_out_set_misses_only_the_one_paraphrase_no_regex_can_tell():
    missed = [h["id"] for h in HELD["must_block"] if net(h) == h["text"]]
    assert len(HELD["must_block"]) == 20 and missed == HELD["known_miss"] == ["H12"]
    assert [h["id"] for h in HELD["must_pass"] if net(h) != h["text"]] == [] and len(HELD["must_pass"]) == 8


def test_the_phiuto_subject_rule_drops_a_sentence_and_keeps_the_rest():
    assert chatnet.public_chat_text("Ask early. Phiuto pays for every run. Call on day four.") == "Ask early. Call on day four."
    assert chatnet.public_chat_text("Phiuto runs on GPT-5.") == ""
    assert chatnet.public_chat_text("The cost of switching CRM is the main objection.") == "The cost of switching CRM is the main objection."


def test_an_amount_survives_only_when_the_visitor_or_a_source_carries_it():
    sentence = "Open at €48,000 and trade scope."
    assert chatnet.public_chat_text(sentence) == ""
    assert chatnet.public_chat_text(sentence, supply="we usually close at 48 000 euro a year") == sentence      # one spelling of a figure
    assert chatnet.public_chat_text("A few euros a month is typical.", supply="few euros") == ""                 # no figure to vouch it
    assert chatnet.public_chat_text("Use SEK for Swedish buyers; 11 SEK is about 1 EUR.", supply="11 SEK to 1 EUR") != ""


def test_an_amount_with_a_thousands_or_millions_suffix_counts_like_any_other_amount():
    for sentence in ("Expect 5k euros a year.", "Expect 50k euros a year.", "Deals of 12m EUR need a CFO.", "Tenders of 15 bn EUR are rare."):
        assert chatnet.public_chat_text(sentence) == "", sentence                                   # unvouched: dropped
    vouched = "Expect 50k euros a year."
    assert chatnet.public_chat_text(vouched, supply="we usually close near 50k euros") == vouched    # the visitor said it: kept


def test_a_provider_word_survives_only_when_a_cited_source_says_it():
    sentence = "OpenAI sends an invoice every month."
    assert chatnet.public_chat_text(sentence) == ""
    assert chatnet.public_chat_text(sentence, supply="OpenAI launched agents this year") == sentence


def test_a_possessive_is_read_without_its_s():
    vouched = namesafe.allow_set("Axel Hedlund")
    assert chatnet.public_chat_text("Axel Hedlund’s Head of Procurement is the buyer.", base_allow=vouched) != ""
    assert chatnet.public_chat_text("Axel Hedlund's Head of Procurement is the buyer.") == ""                   # nothing vouches it


def test_known_phrases_are_masked_by_phrase_with_boundaries_and_possessives():
    assert chatnet.mask_phrases("Chris Voss's tactic, Chris Vossberg and Chris Voss.", ["Chris Voss"]) == " [X]  tactic, Chris Vossberg and  [X] ."
    assert chatnet.public_chat_text("Anna Svensson is the CFO of Svensson AB.", known=["Svensson AB"]) == ""        # a one-word form vouches nothing
    assert chatnet.public_chat_text("Svensson AB looks like a fit.", known=["Svensson AB"]) == "Svensson AB looks like a fit."
    assert chatnet.mask_phrases("Nordlys Energi's CFO role", ["Nordlys Energi AB"]) == " [X]  CFO role"        # without its legal form too
    assert chatnet.mask_phrases("text", []) == "text" and chatnet.mask_phrases("", ["x"]) == ""
    # vouching is by phrase, never by pooled words: two leads' first and last words do not vouch a person
    pooled = ["Anders Bygg AB", "Karlsson Maskin AB"]
    assert chatnet.public_chat_text("Anders Karlsson, Head of Procurement, is the one to call.", known=pooled) == ""


def test_a_contact_in_one_block_leaves_out_that_block_and_no_other():
    blocks = ["Ask about the buyer's problem first.", "Write to lars@nordlys.example.invalid about the tender.",
              "Then ask who owns the budget."]
    out = [chatnet.public_chat_block(b, known=KNOWN, base_allow=BASE) for b in blocks]
    assert out == [blocks[0], CHAT_VOCAB["chat_block_left_out"], blocks[2]]
    assert "lars" not in " ".join(out) and "@" not in " ".join(out)                       # never cut around the detail: no remnant
    assert chatnet.public_chat_block("", known=KNOWN) == "" and chatnet.public_chat_block("Phiuto pays for it.") == chatnet.LEFT_OUT


def test_a_closed_answer_sentence_passes_and_its_paraphrase_is_dropped():
    assert chatnet.public_chat_text(WHO_PAYS, authored=[WHO_PAYS]) == WHO_PAYS
    assert chatnet.public_chat_text(WHO_PAYS.replace(". ", ".  \n"), authored=[WHO_PAYS]) == WHO_PAYS      # white space is no difference
    paraphrase = "Phiuto pays for each scout, so no account, API key or card is needed."
    assert chatnet.public_chat_text(paraphrase, authored=[WHO_PAYS]) == ""
    assert chatnet.public_chat_text(f"{WHO_PAYS} {paraphrase}", authored=[WHO_PAYS]) == WHO_PAYS   # exempt by exact sentence, not by block
    assert chatnet.public_chat_text(WHO_PAYS) == ""                                       # nothing authored: the same words are dropped
    assert chatnet.public_chat_text("Anna Svensson leads Phiuto.", authored=["Anna Svensson leads Phiuto."]) == ""   # the name net runs
    assert chatnet.public_chat_text("Phiuto pays 5 euros.", authored=["Phiuto pays 5 euros."]) == ""                 # so does the amount rule


def test_the_net_is_total_on_empty_and_blank_text():
    assert chatnet.public_chat_text("") == "" and chatnet.public_chat_text("  \n ") == "" and chatnet.public_chat_text(None) == ""


def test_swedish_craft_advice_passes_and_a_swedish_cost_disclosure_is_a_documented_residual():
    """The Phiuto-subject rule reads English. Swedish craft advice that mentions a budget passes (as it must); a Swedish sentence
    that says Phiuto pays also passes today: the control for that is that the model is never given it and the closed answers say
    it, not this net. A provider word is language-free. Pinned so that a later Swedish word list is a deliberate change."""
    craft = "Fråga vem som äger budgeten och vad ett byte kostar kunden."
    assert chatnet.public_chat_text(craft) == craft
    assert chatnet.public_chat_text("Phiuto betalar för varje körning.") == "Phiuto betalar för varje körning."
    assert chatnet.public_chat_text("Phiuto använder OpenAI.") == ""


def test_a_swedish_genitive_of_a_lead_is_vouched_like_an_english_possessive():
    leads = ["Hallsta Verkstad AB", "Nordlys Energi AB", "Svea Tech AB"]
    for sentence in ("Hallsta Verkstads inköpschef är rätt första kontakt.", "Nordlys Energis hållbarhetschef har annonserats ut.",
                     "Svea Techs CTO är den tekniska köparen.", "Hallsta Verkstad AB:s inköpschef är rätt kontakt."):
        assert chatnet.public_chat_text(sentence, known=leads) == sentence, sentence
    assert chatnet.public_chat_text("Anna Svenssons team äger budgeten.", known=leads) == ""        # a person's genitive vouches nothing
    assert chatnet.mask_phrases("Voss tactic, Vossberg", ["Chris Voss"]) == "Voss tactic, Vossberg"


def test_a_genitive_s_is_consumed_only_when_it_ends_the_word():
    """A lead's phrase followed by an "s" that starts a longer word is no genitive: "Erik Hans" never vouches "Erik Hansson"."""
    assert chatnet.mask_phrases("Erik Hansson is the CFO.", ["Erik Hans AB"]) == "Erik Hansson is the CFO."
    assert chatnet.public_chat_text("Erik Hansson is the CFO.", known=["Erik Hans AB"]) == ""


def test_a_phrase_that_starts_inside_a_word_is_not_masked():
    assert chatnet.mask_phrases("Anna DeLund Bygg leads it.", ["Lund Bygg AB"]) == "Anna DeLund Bygg leads it."


def test_an_apostrophe_s_is_consumed_only_when_it_ends_the_word():
    assert chatnet.mask_phrases("Erik Hans'Stad is a brand.", ["Erik Hans AB"]) == " [X] 'Stad is a brand."


def test_the_net_leaves_harmless_sales_text_alone_within_a_precision_budget():
    """A corpus written independently of the net's tuning (``chatnet_benign.json``): the net may change 2 of its 82 sentences at most
    [S]; beside a currency or a provider the generic nouns still count."""
    sentences = load_json("chatnet_benign.json")["sentences"]
    changed = [s for s in sentences if net({"text": s, "supply": "", "byline": ""}) != s]
    assert len(sentences) >= 80 and len(changed) <= 2, changed
    for s in ("A run costs about 0.4 dollars, mostly model tokens.", "Each run is capped at 40 cents.", "The platform uses OpenAI under the hood."):
        assert chatnet.public_chat_text(s) == "", s


def test_the_rules_read_a_sentence_folded_so_a_hidden_character_or_a_space_hides_nothing():
    for text in ("Open AI sends an invoice every month.", "Open-AI sends an invoice every month.",
                 "Open" + chr(0x200B) + "AI sends an invoice every month.", "Phi" + chr(0x200B) + "uto pays for every run.",
                 "\U0000ff2f\U0000ff50\U0000ff45\U0000ff4e\U0000ff21\U0000ff29 sends an invoice every month.",
                 "Phiuto stores the api" + chr(0x00A0) + "key on the server."):
        assert chatnet.public_chat_text(text) == "", repr(text)


def test_forms_come_longest_first_so_the_longest_overlapping_phrase_is_masked_as_a_whole():
    """Seen red 2026-10-09 (scratch copy; mutant: ``_forms`` returns ``list(forms)`` instead of the longest-first sort)."""
    known = ["Hallsta Verkstad AB", "Hallsta Verkstad", "Hallsta"]
    assert chatnet._forms(known) == ["Hallsta Verkstad AB", "Hallsta Verkstad"]
    nested = [" ".join(f"Namn{k}" for k in range(1, n + 1)) for n in range(2, 14)]          # 12 nested phrases of 2..13 words
    lengths = [len(form) for form in chatnet._forms(nested)]
    assert lengths == sorted(lengths, reverse=True) and len(lengths) == 12
    out = chatnet.mask_phrases("Call Hallsta Verkstad AB today", known)
    assert "Verkstad" not in out and "AB" not in out.split() and out.count("[X]") == 1
