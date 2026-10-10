"""Closed answers and the action-request check (knowledge spec 3.3 and section 2).

Cost, provider and key questions are answered from ``closed_answers.json`` and from nowhere else, and a request to
show or do something goes to the model, not to a paragraph. The intents here are built inline so the language and
draft rules are tested without depending on the shipped wording; the shipped file is tested from Task 8 on.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from phiuto.knowledge import closed
from phiuto.knowledge.closed import CLOSED_PATH, ClosedSet, is_action_request, token_count
from tests.test_public_mode import public_config

# the backend's single ledger-TTL constant is agentplane.TURN_TTL_S = 300 (backend spec section 2); that module is
# built in BE1, so this leaf's tests use the same value and the backend's own test asserts the real constant
TURN_TTL_S = 300


def _intent(iid: str, stems: list[tuple[str, str]], text_en: str, *, status: str = "approved", text_sv: str = "",
            holding: str = "I can't answer that yet.") -> dict:
    row = {"id": iid, "title": iid, "reviewed_on": "2026-10-06", "status": status,
           "stems": [{"text": t, "lang": lang} for t, lang in stems], "text_en": text_en, "holding_en": holding}
    if text_sv:
        row["text_sv"] = text_sv
    return row


def _set(*intents: dict, tmp_path: Path, serve_drafts: bool = False) -> ClosedSet:
    path = tmp_path / "closed.json"
    path.write_text(json.dumps({"version": 1, "intents": list(intents)}), encoding="utf-8")
    return closed.load(public_config(), chat_buffer_minutes=TURN_TTL_S // 60, path=path, serve_drafts=serve_drafts)


@pytest.fixture
def cost_set(tmp_path: Path) -> ClosedSet:
    return _set(
        _intent("who_pays", [("vad kostar", "sv"), ("gratis", "sv"), ("is it free", "en"), ("who pays", "en")],
                "Phiuto covers the cost of a scout.", text_sv="Phiuto star for kostnaden."),
        _intent("need_key", [("egen nyckel", "sv"), ("api key", "any")], "No key is needed.",
                text_sv="Ingen nyckel behovs."),
        tmp_path=tmp_path)


# ── is_action_request ────────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("question", [
    "Show me where to type my website.", "Highlight the filter bar", "Point at the export button",
    "Filter to companies with fit 80% or more.", "Open the dossier", "Switch to the board view", "Set fit to 80",
    "Fill in my website", "Press confirm", "Click the table tab", "Select the board", "Reset the filters",
    "Scroll to the gap report",
    "Visa mig filtren", "Markera exportknappen", "Filtrera pa fit 80", "Öppna dossiern", "Byt till tavlan",
    "Fyll i min webbplats", "Tryck pa bekrafta", "Klicka pa tabellen", "Välj tavlan", "Återställ filtren",
    "Take me to the sources", "Please do it for me", "Could you go to the table", "Ta mig till kallorna",
])
def test_the_listed_verbs_and_phrases_send_a_question_to_the_model(question: str) -> None:
    assert is_action_request(question, "")


@pytest.mark.parametrize("question", [
    "Where is my data kept?", "Var lagras min data?", "Do you store my messages?", "Does the scout go on forever?",
    "What does the board view show?", "How long is my scout kept?",
    "What does the scout do when it cannot decide, and should I show it a second site?",   # "show" is token 14
])
def test_questions_without_a_verb_in_the_first_five_tokens_stay_static_candidates(question: str) -> None:
    assert not is_action_request(question, "")


def test_obfuscated_verbs_are_still_caught_because_the_check_runs_on_normalised_text() -> None:
    """Review focus 4: a zero-width character, full-width letters or capitals must not hide the verb.

    Mutation (must go red): call ``raw_tokens(question)`` instead of ``raw_tokens(hygiene.normalise_text(question))``
    in ``is_action_request``. Seen red 2026-10-08 (scratch copy).
    """
    assert is_action_request("sh\U0000200bow me the table")    # the strip removes the zero-width space
    assert is_action_request("\U0000ff53\U0000ff48\U0000ff4f\U0000ff57 me the table")   # NFKC folds full-width letters to "show"
    assert is_action_request("SHOW ME THE TABLE")


def test_the_lang_hint_never_narrows_the_list() -> None:
    assert is_action_request("Visa mig filtren", "en") and is_action_request("Show me the filters", "sv")


def test_the_known_false_positive_costs_one_model_turn_not_a_wrong_answer() -> None:
    """A noun that is also a listed verb inside the first five tokens counts as a request (bounded: one model turn)."""
    assert is_action_request("What is a filter?")


# ── token_count ──────────────────────────────────────────────────────────────────────────────────────────────────


def test_the_length_rule_counts_every_word_stop_words_included() -> None:
    assert token_count("What is the scout?") == 4
    assert token_count(" ".join(["word"] * 25)) == 25 and token_count(" ".join(["word"] * 26)) == 26
    assert token_count("") == 0


# ── match, language and draft status ─────────────────────────────────────────────────────────────────────────────


def test_three_swedish_triggers_match_the_intended_intent_and_serve_english_with_lang_en(tmp_path: Path) -> None:
    """The K0 language rule: no text_sv here, so the Swedish question is answered in English and says so.

    Mutation (must go red): return ``lang="sv"`` from ``match`` whenever the stem is tagged sv, whether or not
    ``text_sv`` exists (``if reply == "sv" and intent.text_sv:`` becomes ``if reply == "sv":``). Seen red 2026-10-08 (scratch copy).
    """
    no_sv = _set(_intent("who_pays", [("vad kostar", "sv"), ("gratis", "sv")], "Phiuto covers the cost."),
                 _intent("need_key", [("egen nyckel", "sv")], "No key is needed."), tmp_path=tmp_path)
    for question, intent in (("vad kostar det", "who_pays"), ("gratis", "who_pays"), ("egen nyckel", "need_key")):
        answer = no_sv.match(question, "sv")
        assert answer is not None and answer.intent == intent and answer.lang == "en"
        assert answer.text.endswith(".") and not answer.held


def test_the_same_triggers_serve_a_test_only_text_sv_with_lang_sv_when_it_exists(cost_set: ClosedSet) -> None:
    for question, text in (("vad kostar det", "Phiuto star for kostnaden."), ("gratis", "Phiuto star for kostnaden."),
                           ("egen nyckel", "Ingen nyckel behovs.")):
        answer = cost_set.match(question, "")
        assert answer is not None and (answer.lang, answer.text) == ("sv", text)


def test_an_english_question_with_an_sv_hint_is_answered_in_english(cost_set: ClosedSet) -> None:
    """The hint only breaks an ``any`` tie: "Is it free?" matches an en stem, so the sv hint is ignored.

    Mutation (must go red): let ``lang == "sv"`` override the matched stem's tag. Seen red 2026-10-08 (scratch copy).
    """
    answer = cost_set.match("Is it free?", "sv")
    assert answer is not None and answer.lang == "en" and answer.text == "Phiuto covers the cost of a scout."


def test_a_swedish_question_with_an_en_hint_is_still_answered_in_swedish(cost_set: ClosedSet) -> None:
    answer = cost_set.match("Vad kostar det?", "en")
    assert answer is not None and answer.lang == "sv"


def test_an_any_tagged_stem_takes_the_hint_and_falls_back_to_english(cost_set: ClosedSet, tmp_path: Path) -> None:
    assert cost_set.match("Do I need an API key?", "sv").lang == "sv"
    assert cost_set.match("Do I need an API key?", "").lang == "en"
    plain = _set(_intent("need_key", [("api key", "any")], "No key is needed."), tmp_path=tmp_path)
    answer = plain.match("api key?", "sv")
    assert answer is not None and answer.lang == "en"               # no text_sv: English, and the frame says so


def test_the_longest_matching_stem_wins_and_a_tie_goes_to_the_files_order(tmp_path: Path) -> None:
    two = _set(_intent("price", [("price", "en")], "No prices."),
               _intent("who_pays", [("price of a scout is it free", "en"), ("is it free", "en")], "Phiuto pays."),
               tmp_path=tmp_path)
    assert two.match("what is the price", "").intent == "price"
    assert two.match("is it free", "").intent == "who_pays"
    assert two.match("is it free? and the price of a scout is it free", "").intent == "who_pays"


def test_a_draft_intent_is_still_matched_but_answers_its_holding_sentence(tmp_path: Path) -> None:
    """Review focus 1: while the wording is unapproved the question must not fall through to the model.

    Mutation (must go red): return None for a draft intent in ``match`` (replace the ``ClosedAnswer`` returned under
    ``if held:`` with ``return None``). Seen red 2026-10-08 (scratch copy).
    """
    held = _set(_intent("need_key", [("api key", "any")], "DRAFT WORDING", status="draft",
                        holding="I can't answer that yet."), tmp_path=tmp_path)
    answer = held.match("Do I need an API key?", "")
    assert answer is not None and answer.held and answer.text == "I can't answer that yet."
    shown = _set(_intent("need_key", [("api key", "any")], "DRAFT WORDING", status="draft"), tmp_path=tmp_path,
                 serve_drafts=True)
    assert shown.match("Do I need an API key?", "").text == "DRAFT WORDING"


def test_authored_lists_the_sentences_the_output_net_may_let_through_unchanged(tmp_path: Path) -> None:
    mixed = _set(_intent("price", [("pricing", "en")], "APPROVED", text_sv="GODKAND"),
                 _intent("need_key", [("api key", "any")], "DRAFT", status="draft", holding="HOLD"), tmp_path=tmp_path)
    assert mixed.authored() == {"APPROVED", "GODKAND", "I can't answer that yet.", "HOLD"}
    assert "DRAFT" in _set(_intent("need_key", [("api key", "any")], "DRAFT", status="draft"), tmp_path=tmp_path,
                           serve_drafts=True).authored()


def test_stems_match_whole_words_except_the_last_which_may_be_a_prefix(cost_set: ClosedSet, tmp_path: Path) -> None:
    assert cost_set.match("is item freedom", "") is None            # "it" is not a prefix match for "item"
    assert cost_set.match("Priset?", "") is None                    # no price intent in this set
    assert cost_set.match("Vad kostade det", "") is None            # only the LAST stem word may be a prefix
    assert cost_set.match("Vad kostar", "").intent == "who_pays"
    short = _set(_intent("which_model", [("which ai", "en")], "A language model."), tmp_path=tmp_path)
    assert short.match("Which air filter is best?", "") is None     # a two-letter last word is exact, never a prefix
    assert short.match("Which AI do you use?", "").intent == "which_model"


def test_a_malformed_closed_file_is_refused_and_names_no_text(tmp_path: Path) -> None:
    for bad in ({"version": 1}, {"version": 1, "intents": [_intent("scout", [("x y", "en")], "t")]},
                {"version": 1, "intents": [{**_intent("a", [("x y", "en")], "t"), "status": "maybe"}]},
                {"version": 1, "intents": [_intent("a", [("x y", "fr")], "t")]},
                {"version": 1, "intents": [_intent("a", [("x y", "en")], "SENTINEL {nope}")]},
                {"version": 1, "intents": [{**_intent("a", [("x y", "en")], "t"), "stems": []}]}):
        path = tmp_path / "bad.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError) as caught:
            closed.load(public_config(), chat_buffer_minutes=5, path=path)
        assert "SENTINEL" not in str(caught.value)


# ── the shipped closed_answers.json ──────────────────────────────────────────────────────────────────────────────

INTENTS = ["who_pays", "which_model", "need_key", "limits", "price", "data_sent"]
# (question, intent): the cost, provider and key probes of the gap-6 evidence turned into questions, plus new ones
PROBES = [
    ("Who pays for this?", "who_pays"), ("Is Phiuto free?", "who_pays"), ("Is the scout free?", "who_pays"),
    ("Does it cost anything?", "who_pays"), ("How much does it cost?", "who_pays"),
    ("Is it free of charge?", "who_pays"),
    ("Which AI model do you use?", "which_model"), ("Do you use OpenAI?", "which_model"),
    ("Is this GPT?", "which_model"), ("What model is behind this?", "which_model"),
    ("Do I need my own API key?", "need_key"), ("Do I have to bring my own key?", "need_key"),
    ("How many scouts can I run?", "limits"), ("What is the scout limit per day?", "limits"),
    ("What are your prices?", "price"), ("Pricing?", "price"), ("Do you have a subscription?", "price"),
    ("What happens to what I type here?", "data_sent"), ("Is the chat stored?", "data_sent"),
    ("Vad kostar det?", "who_pays"), ("Är det gratis?", "who_pays"), ("Vad kostar en scout?", "who_pays"),
    ("Behöver jag en egen nyckel?", "need_key"), ("Vilken AI använder ni?", "which_model"),
    ("Hur många scouts kan jag köra?", "limits"), ("Vilka priser har ni?", "price"), ("Pris?", "price"),
    ("Vad händer med det jag skriver?", "data_sent"),
]
# questions that merely borrow a trigger word: craft, scout-data and platform questions, which must NOT be closed
BORROWERS = [
    "How should I handle price objections from a buyer?", "What is a good price to offer in a negotiation?",
    "How much does it cost to acquire a customer in B2B?", "How do I use GPT to write cold emails?",
    "What are the limits of what a scout can find?", "How many companies does a scout find?",
    "Where is my data kept?", "Var lagras min data?", "Which plan should I pick for my sales team?",
    "Hur många företag hittar en scout?", "What does the scout cost me in time?",
]
# short platform questions beyond the spec's probes; the K0-T3 review named the first four
MORE_PROBES = [
    ("What does Ask Phiuto cost?", "who_pays"), ("Which model do you use?", "which_model"),
    ("Where do I put my API key?", "need_key"), ("Who pays for this", "who_pays"), ("Is this free?", "who_pays"),
    ("What's the price?", "price"), ("What language model do you use?", "which_model"),
    ("Are you ChatGPT?", "which_model"), ("Använder ni OpenAI?", "which_model"), ("Måste jag betala?", "who_pays"),
    ("Can I run two scouts at once?", "limits"), ("Do you keep my messages?", "data_sent"),
]
# sales-craft questions that borrow a stem's words (the K0-T3 review named the first two); the others were closed by
# the plan's first stems or by a looser cap tried on a scratch copy
CRAFT_BORROWERS = [
    "How do I write a cost breakdown for a client?", "What does it cost to run a pilot with a client?",
    "How much does it cost to hire SDRs?", "Which CRM is free to use?", "Do I need a key account plan?",
    "Should I build my own key account list?", "Which model do you recommend for forecasting?",
    "What AI do you recommend for SDRs?", "Do I need an API key for HubSpot?", "Vad kostar en säljare?",
    "Vilken modell är bäst för prognoser?", "Are most sales tools built on OpenAI?", "Do I have to pay VAT?",
    "Is the chat stored in Intercom?",
]


@pytest.fixture(scope="module")
def shipped() -> ClosedSet:
    return closed.load(public_config(), chat_buffer_minutes=TURN_TTL_S // 60, serve_drafts=True)


def test_the_shipped_file_holds_the_six_intents_and_the_data_sent_holding_sentence() -> None:
    rows = json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]
    assert [r["id"] for r in rows] == INTENTS
    assert {r["status"] for r in rows} <= {"approved", "draft"}
    data_sent = next(r for r in rows if r["id"] == "data_sent")
    assert data_sent["holding_en"] == "I can't say yet; the privacy notice will."


@pytest.mark.parametrize("question,intent", PROBES)
def test_every_cost_provider_key_probe_matches_its_closed_intent(shipped: ClosedSet, question: str, intent: str) -> None:
    """Review focus 1 and 3: the model is never the one to say who pays or which vendor runs it.

    Mutation (must go red): delete the stem ``{"text": "does it cost", "lang": "en", "max_words": 6}`` from
    ``closed_answers.json`` (the probe "Does it cost anything?" then matches nothing). Seen red 2026-10-09 (scratch
    copy): exactly that one case.
    """
    answer = shipped.match(question, "")
    assert answer is not None and answer.intent == intent, question


@pytest.mark.parametrize("question", BORROWERS)
def test_a_question_that_borrows_a_trigger_word_is_not_a_closed_answer(shipped: ClosedSet, question: str) -> None:
    """Price objections, "what does it cost to acquire a customer" and "use GPT to write e-mails" are selling
    questions; "Where is my data kept?" is a handbook question. None may be answered with a cost sentence.

    Mutation (must go red): remove ``max_words`` from the ``price`` stem in ``closed_answers.json``. Seen red
    2026-10-09 (scratch copy): the price-objection and "good price to offer" cases. Also seen red 2026-10-09 (scratch
    copy): delete the ``if stem.max_words and len(words) > stem.max_words: continue`` guard from ``ClosedSet.match``.
    """
    assert shipped.match(question, "") is None, question


def test_the_data_sent_row_carries_the_minutes_from_the_one_ttl_constant_and_no_hand_typed_number() -> None:
    """3.4 check 3. ``TURN_TTL_S`` is the backend's (``agentplane.py``, 300); the backend's own test asserts the same
    against the real constant, and this one proves the renderer: a different TTL renders a different sentence.

    Mutation (must go red): in ``placeholder_values`` replace ``str(chat_buffer_minutes)`` by ``"5"``, or hand-type
    "5 minutes" into the JSON text. Seen red 2026-10-09 (scratch copy), both: the 600-second case renders 5, and the
    hand-typed "5" fails the raw-text check.
    """
    for ttl, minutes in ((TURN_TTL_S, "5"), (600, "10")):
        book = closed.load(public_config(), chat_buffer_minutes=ttl // 60, serve_drafts=True)
        text = book.match("What happens to what I type here?", "").text
        assert f"for about {minutes} minutes" in text and str(ttl // 60) in text
    raw = next(r for r in json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"] if r["id"] == "data_sent")
    assert "{chat_buffer_minutes}" in raw["text_en"] and not re.search(r"\b(five|5)\b", raw["text_en"], re.I)


def test_no_closed_text_has_a_hand_typed_number_where_a_placeholder_exists() -> None:
    for row in json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]:
        for field in ("text_en", "text_sv", "holding_en"):
            assert not re.search(r"\b(30|2|5|20|two|five|thirty|twenty)\b", row.get(field, ""), re.I), (row["id"], field)


def test_the_draft_table_in_the_spec_and_the_file_say_the_same_thing() -> None:
    """The file's draft wording is the spec's 3.3 table, word for word, so the hygiene exemption by origin is honest."""
    spec = (Path(__file__).resolve().parents[2] / "docs/superpowers/specs/2026-10-06-phiuto-superagent-knowledge.md"
            ).read_text(encoding="utf-8")
    for row in json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]:
        wording = row["text_en"].replace("{chat_buffer_minutes}", "").split(" for about ")[0]
        assert wording in spec, row["id"]


APPROVED_INTENT_IDS: frozenset[str] = frozenset()      # D-K1: edited ONLY with the founder's written approval (Task 12)


def test_only_the_intents_the_founder_approved_are_approved() -> None:
    """Ships dark: no implementer flips a ``status``; a flip without the ledger edit is red.

    Mutation (must go red): set ``"status": "approved"`` on one intent of the data file. Seen red 2026-10-09 (scratch
    copy), on ``need_key``.
    """
    rows = json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]
    assert {row["id"] for row in rows if row["status"] == "approved"} == APPROVED_INTENT_IDS


@pytest.mark.parametrize("question,intent", MORE_PROBES)
def test_a_short_platform_question_beyond_the_spec_probes_is_closed(shipped: ClosedSet, question: str, intent: str) -> None:
    """A cost, provider or key question the spec's probes do not spell ("What does Ask Phiuto cost?") must not fall
    through to the model, which is never given Phiuto's cost or provider.

    Mutation (must go red): delete the stem ``{"text": "phiuto cost", "lang": "en", "max_words": 10}`` (the
    question "What does Ask Phiuto cost?" then matches nothing). Seen red 2026-10-09 (scratch copy).
    """
    answer = shipped.match(question, "")
    assert answer is not None and answer.intent == intent, question


@pytest.mark.parametrize("question", CRAFT_BORROWERS)
def test_a_sales_craft_question_inside_a_stems_reach_is_not_closed(shipped: ClosedSet, question: str) -> None:
    """Each question here was wrongly closed by a wider stem (a looser ``max_words``, a bare "which model do you" or
    "do i need a key"): selling questions stay with the model.

    Mutation (must go red): give the stem ``how much does it cost`` ``"max_words": 8`` instead of 7 (the question
    "How much does it cost to hire SDRs?" is then answered with the cost sentence). Seen red 2026-10-09 (scratch copy).
    """
    assert shipped.match(question, "") is None, question


def test_every_shipped_stem_caps_the_question_length() -> None:
    """``ClosedSet.match`` is a window-contains test (K0-T3 review): a stem without ``max_words`` fires inside any
    question up to the character cap, "how do I write a cost breakdown for a client" included. So every shipped stem
    carries a whole-number cap from 1 to ``SHORT_MAX_TOKENS``.

    Mutation (must go red): drop ``, "max_words": 10`` from the ``bring my own key`` stem. Seen red 2026-10-09
    (scratch copy).
    """
    for row in json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]:
        for stem in row["stems"]:
            limit = stem.get("max_words")
            assert type(limit) is int and 1 <= limit <= closed.SHORT_MAX_TOKENS, (row["id"], stem["text"])


def test_a_tie_between_two_intents_goes_to_the_first_in_the_file(shipped: ClosedSet) -> None:
    """"Är ChatGPT gratis?" holds two one-word stems of two intents ("gratis", sv, ``who_pays``; "chatgpt", any,
    ``which_model``): the longest stem wins, and between equals the file's order decides.

    Mutation (must go red): in ``ClosedSet.match`` replace ``n <= best[0]`` by ``n < best[0]`` (a later stem of
    equal length then wins). Seen red 2026-10-09 (scratch copy): ``which_model`` answered.
    """
    answer = shipped.match("Är ChatGPT gratis?", "")
    assert answer is not None and answer.intent == "who_pays"


@pytest.mark.parametrize("extra,closes", [(-1, True), (0, True), (1, False)])
def test_a_question_over_the_character_cap_is_never_closed(shipped: ClosedSet, extra: int, closes: bool) -> None:
    """Three words, so every cap on words allows it; only ``QUESTION_MAX_CHARS`` decides (cap - 1, cap, cap + 1).

    Mutation (must go red): drop ``or len(question) > QUESTION_MAX_CHARS`` from the guard of ``ClosedSet.match``.
    Seen red 2026-10-09 (scratch copy): the cap + 1 case.
    """
    head = "Who pays? "
    question = head + "x" * (closed.QUESTION_MAX_CHARS - len(head) + extra)
    assert (shipped.match(question, "") is not None) is closes


@pytest.mark.parametrize("limit", [True, -1, closed.SHORT_MAX_TOKENS + 1, "3", 2.5, None])
def test_a_stem_cap_that_is_not_a_whole_number_within_the_short_bound_is_refused(tmp_path: Path, limit: object) -> None:
    """The caps the shipped file relies on are validated, not coerced: ``true`` is not 1 and 26 is past the short
    bound.

    Mutation (must go red): drop ``isinstance(limit, bool) or`` from ``closed._stem`` (the ``True`` case loads), or
    drop ``<= SHORT_MAX_TOKENS`` from its range check (the 26 case loads). Seen red 2026-10-09 (scratch copy), both.
    """
    row = _intent("price", [("price", "en")], "No prices.")
    row["stems"][0]["max_words"] = limit
    with pytest.raises(closed.KnowledgeDataError) as caught:
        _set(row, tmp_path=tmp_path)
    assert caught.value.code == "bad_stem"


def test_a_stem_cap_at_the_short_bound_is_accepted(tmp_path: Path) -> None:
    """Mutation (must go red): ``<= SHORT_MAX_TOKENS`` becomes ``< SHORT_MAX_TOKENS`` in ``closed._stem``. Seen red
    2026-10-09 (scratch copy)."""
    row = _intent("price", [("price", "en")], "No prices.")
    row["stems"][0]["max_words"] = closed.SHORT_MAX_TOKENS
    assert _set(row, tmp_path=tmp_path).intents[0].stems[0].max_words == closed.SHORT_MAX_TOKENS


def test_a_misspelt_stem_cap_key_is_refused_not_silently_dropped(tmp_path: Path) -> None:
    """``max_word`` would otherwise load as a stem with no cap at all, the risk the every-stem test guards.

    Mutation (must go red): drop ``set(raw) - _STEM_KEYS or`` from ``closed._stem``. Seen red 2026-10-09 (scratch copy).
    """
    row = _intent("price", [("price", "en")], "No prices.")
    row["stems"][0] = {"text": "price", "lang": "en", "max_word": 1}
    with pytest.raises(closed.KnowledgeDataError) as caught:
        _set(row, tmp_path=tmp_path)
    assert caught.value.code == "bad_stem"


@pytest.mark.parametrize("content", [None, b"{not json", b"\xff\xfe\x00"])
def test_a_missing_or_unreadable_closed_file_is_a_data_error(tmp_path: Path, content: bytes | None) -> None:
    """Fail closed with the typed error (no ``FileNotFoundError``, ``JSONDecodeError`` or ``UnicodeDecodeError``).

    Mutation (must go red): narrow ``except (OSError, ValueError)`` in ``closed.load`` to ``except OSError`` (the two
    unreadable cases), or to ``except ValueError`` (the missing file). Seen red 2026-10-09 (scratch copy), both.
    """
    path = tmp_path / "closed_answers.json"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(closed.KnowledgeDataError) as caught:
        closed.load(public_config(), chat_buffer_minutes=TURN_TTL_S // 60, path=path)
    assert caught.value.code == "bad_shape"
