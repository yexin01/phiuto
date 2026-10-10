"""``answer.resolve``: the model's answer becomes what the page receives, and nothing the model says about status, source, link or
intent is trusted (backend spec section 4, "Citation resolution"; claim rules R1 to R7 are driven through the knowledge part's real
``grade``). Also the closed-enum intent test (threat T6) and the "no agent module can reach the runs plane" walk.

Mutations, each applied to a SCRATCH COPY of the package (the permission layer refuses an in-repo mutant of a security module), the
named test run there, then the copy restored and compared byte for byte with the repo file:
* seen red 2026-10-08 (scratch copy): M8.1 ``text = claim.text`` (no URL and link strip)  -> test_urls_markdown_and_unlisted_hosts_never_reach_the_wire
* seen red 2026-10-08 (scratch copy): M8.2 the ``if i in in_table`` filter removed from the source ids  -> test_a_source_id_the_table_does_not_hold_never_reaches_the_wire
* seen red 2026-10-08 (scratch copy): M8.3 ``grade(...)`` replaced by the model's proposed claims  -> test_claim_rule_r1_stated_needs_a_reviewed_source_and_a_verbatim_quote
* seen red 2026-10-08 (scratch copy): M8.4 the R4 wrapper removed  -> test_claim_rule_r4_unknown_needs_a_tool_call_this_turn
* seen red 2026-10-08 (scratch copy): M8.5 ``"cited": s["id"] in cited`` replaced by ``True``  -> test_claim_rule_r6_cited_is_true_only_for_ids_a_final_claim_uses
* seen red 2026-10-08 (scratch copy): M8.6 a block's text taken from its first claim only  -> test_block_text_is_derived_from_the_graded_claims
* seen red 2026-10-08 (scratch copy): M8.7 the ``MAX_CHARS`` guard removed  -> test_the_caps_hold
* seen red 2026-10-08 (scratch copy): M8.8 a ``get_plane`` name added to an agent module (actions.py)  -> test_no_agent_module_references_the_runs_plane
* seen red 2026-10-08 (scratch copy): M8.9 the block-level net removed  -> test_a_name_in_one_block_leaves_out_that_block_and_no_other
* seen red 2026-10-08 (scratch copy): M8.10 ``quote = strip_links(...)`` without the strip  -> test_a_verified_quote_that_holds_a_link_reaches_the_wire_without_it
* seen red 2026-10-08 (scratch copy): M8.11 the ``cited`` recompute removed from ``finish_screen``  -> test_a_source_a_withheld_block_cited_is_no_longer_cited_and_a_name_in_a_title_is_withheld
* seen red 2026-10-08 (scratch copy): M8.12 a figure suggestion is vetted by a second rule  -> test_a_suggestion_with_a_decimal_figure_is_vetted_by_knowledge_not_by_a_second_rule
* seen red 2026-10-08 (scratch copy): M8.13 the ``moved`` block uncapped  -> test_a_cap_is_never_passed_by_a_figure_suggestion_and_the_join_is_counted
* seen red 2026-10-08 (scratch copy): M8.14 fit stops shrinking  -> test_resolve_always_builds_a_frame_the_projector_accepts
* seen red 2026-10-08 (scratch copy): M8.15 a lone surrogate survives the link strip  -> test_the_model_text_with_a_lone_surrogate_and_an_intent_inside_the_envelope_both_reach_the_wire
* seen red 2026-10-08 (scratch copy): M8.16 the tab-in-scheme pattern removed  -> test_urls_markdown_and_unlisted_hosts_never_reach_the_wire
* seen red 2026-10-08 (scratch copy): M8.17 the supply is read again for every sentence  -> test_the_supply_is_read_once_per_answer
* seen red 2026-10-08 (scratch copy): M8.18 kept suggestions not held to ``SUGGESTION_CHARS_MAX``  -> test_a_suggestion_longer_than_the_projector_reads_is_dropped_and_never_drops_the_frame
* seen red 2026-10-08 (scratch copy): M8.19 ``fit`` no longer recomputes ``cited`` after dropping a claim  -> test_fit_frees_the_sources_of_the_claims_it_drops
* seen red 2026-10-08 (scratch copy): M8.20 ``StepOut.action_id: Any``  -> test_a_step_holds_strings_only_so_validate_intent_never_meets_another_type
* seen red 2026-10-08 (scratch copy): M8.21 ``StepOut.args_json: Any``  -> test_a_step_holds_strings_only_so_validate_intent_never_meets_another_type
Fix round 1 (BE0-T8 review), same method; M8.15's anchor is now ``normalise_text(drop_surrogates(...))`` -> ``normalise_text(text ...)``:
* seen red 2026-10-08 (scratch copy): F1 ``strip_links`` without ``normalise_text`` first  -> test_an_unseen_character_inside_a_link_never_hides_it_from_the_strip
* seen red 2026-10-08 (scratch copy): F2 ``partial_answer`` not through ``fit``  -> test_the_partial_answer_always_fits_the_projector_and_holds_at_most_max_sources
* seen red 2026-10-08 (scratch copy): F2-R5 ``partial_answer`` rows uncapped  -> test_the_partial_answer_always_fits_the_projector_and_holds_at_most_max_sources
* seen red 2026-10-08 (scratch copy): F3-R3 ``_wire_claim``'s ``[:400]`` quote cap removed  -> test_a_grounded_quote_longer_than_the_projector_reads_is_cut_to_its_cap
* seen red 2026-10-08 (scratch copy): F3-R6 the moved block ignores ``MAX_BLOCKS``  -> test_a_moved_figure_suggestion_never_adds_a_ninth_block
* seen red 2026-10-08 (scratch copy): F3-R4 the ``MAX_SUGGESTIONS`` slice removed  -> test_at_most_max_suggestions_are_kept
* seen red 2026-10-08 (scratch copy): F3-R9 ``screen_suggestions`` keeps on truthiness, not ``== s``  -> test_a_suggestion_the_net_only_half_keeps_is_dropped_whole
* seen red 2026-10-08 (scratch copy): F4-copy ``fit`` without its ``copy.deepcopy``  -> test_fit_never_changes_the_answer_it_is_given
* seen red 2026-10-08 (scratch copy): F4-frozen ``"frozen": False``  -> test_the_schema_is_frozen_and_closed
* seen red 2026-10-08 (scratch copy): F4-extra ``"extra": "ignore"``  -> test_the_schema_is_frozen_and_closed
Lane fix round (BE0 lane review), same method; every mutant above re-run on the fixed module (M8.15 now ``_visible(text ...)``, F1
now ``normalise_text`` removed around ``_visible``), all seen red again 2026-10-08:
* seen red 2026-10-08 (scratch copy): L1 ``strip_links`` without ``_visible``  -> test_an_unseen_character_inside_a_link_never_hides_it_from_the_strip
* seen red 2026-10-08 (scratch copy): L1-money the same mutant  -> test_an_unseen_character_never_hides_phiutos_cost_from_the_net
* seen red 2026-10-08 (scratch copy): L1-ranges ``_visible`` drops Cf only (``IGNORABLE_RANGES`` unused)  -> test_an_unseen_character_inside_a_link_never_hides_it_from_the_strip
* seen red 2026-10-08 (scratch copy): L2 ``_plain_slots`` never blanks  -> test_a_link_in_a_page_written_title_or_publisher_blanks_that_field
"""

from __future__ import annotations

import ast
import asyncio
import copy
import json
import random
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

from phiuto.agent import actions, answer, chatnet, wire
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut, StepOut
from tests.agent_fixtures import corpus_classes, load_corpus, net_context
from tests.agent_tables import PAGE, QUOTE, source, table

CORPUS = load_corpus()
PHIUTO = Path(__file__).resolve().parents[1] / "phiuto"
WIRE_SOURCE_KEYS = {"id", "host", "url", "title", "publisher", "tier", "cls", "access", "fetched_at", "published", "stale", "cited"}


def claim(text="Swedish firms posted many sales manager roles.", status="stated", ids=("s1",), quote=QUOTE):
    return ClaimOut(text=text, status=status, source_ids=list(ids), quote=quote)


def make(*blocks, suggestions=(), lang="en", draft=False, mode="none", steps=()):
    return ChatAnswerOut(blocks=[BlockOut(claims=list(b)) for b in blocks], suggestions=list(suggestions), lang=lang, draft=draft,
                         intent_mode=mode, steps=[StepOut(action_id=i, args_json=json.dumps(a)) for i, a in steps])


def statuses(resolved):
    return [c["status"] for b in resolved.answer["blocks"] for c in b["claims"]]


def test_claim_rule_r1_stated_needs_a_reviewed_source_and_a_verbatim_quote():
    t = table(source("s1"), source("s2", tier="unreviewed", host="blog.example.invalid"))
    stated = answer.resolve(make([claim()]), t, tool_calls=1)
    assert statuses(stated) == ["stated"] and stated.answer["blocks"][0]["claims"][0]["quote"] == QUOTE
    assert statuses(answer.resolve(make([claim(ids=("s2",))]), t, tool_calls=1)) == ["inferred"]      # a page off the registry
    assert statuses(answer.resolve(make([claim(quote="the office counted nine thousand roles")]), t, tool_calls=1)) == ["inferred"]
    assert statuses(answer.resolve(make([claim(status="inferred")]), t, tool_calls=1)) == ["stated"]   # the model's word is advisory
    assert statuses(answer.resolve(make([claim(ids=("s1", "s2"))]), t, tool_calls=1)) == ["inferred"]  # any unreviewed source lowers it


def test_claim_rule_r2_a_source_nothing_was_read_from_cannot_make_a_claim_stated():
    t = table(source("s1", access="snippet", text=""), source("s2", access="link_only", text=""))
    for ids in (("s1",), ("s2",)):
        assert statuses(answer.resolve(make([claim(ids=ids)]), t, tool_calls=2)) == ["inferred"]


def test_claim_rule_r3_a_claim_with_no_resolvable_id_has_no_source_ids():
    t = table(source("s1"))
    for ids in ((), ("s9",), ("https://stats.example.invalid/x",)):
        resolved = answer.resolve(make([claim(ids=ids, status="stated")]), t, tool_calls=1)
        assert resolved.answer["blocks"][0]["claims"][0]["source_ids"] == []
        assert statuses(resolved) == ["unknown"]                                      # grade rule 6: "Couldn't verify"


def test_claim_rule_r4_unknown_needs_a_tool_call_this_turn():
    t = table(source("s1"))
    assert statuses(answer.resolve(make([claim(ids=())]), t, tool_calls=0)) == ["inferred"]
    assert statuses(answer.resolve(make([claim(ids=())]), t, tool_calls=3)) == ["unknown"]


def test_claim_rule_r5_every_source_field_comes_from_the_table():
    t = table(source("s1", tier="A", cls="law", title="The Act"),
              source("own:scout", kind="scout", host="", url="", tier="own", cls="own", access="own", text=""))
    rows = answer.resolve(make([claim()]), t, tool_calls=1).answer["sources"]
    assert [set(r) for r in rows] == [WIRE_SOURCE_KEYS, WIRE_SOURCE_KEYS]
    assert rows[0]["tier"] == "A" and rows[0]["cls"] == "law" and rows[0]["title"] == "The Act"
    assert rows[1]["id"] == "own:scout" and rows[1]["url"] == "" and rows[1]["host"] == ""
    assert PAGE[:20] not in json.dumps(rows)                                          # the fetched text is never on the wire


def test_claim_rule_r6_cited_is_true_only_for_ids_a_final_claim_uses():
    t = table(source("s1"), source("s2", url="https://other.example.invalid/s2"), source("s3"))
    rows = answer.resolve(make([claim(ids=("s2", "s7"))]), t, tool_calls=1).answer["sources"]
    assert [(r["id"], r["cited"]) for r in rows] == [("s2", True), ("s1", False), ("s3", False)]   # cited first, table order kept


def test_claim_rule_r7_an_outside_source_never_raises_a_scout_claim():
    t = table(source("s1"), source("own:scout", kind="scout", host="", url="", tier="own", cls="own", access="own",
                                   text="The scout found 12 companies."))
    assert statuses(answer.resolve(make([claim(ids=("own:scout", "s1"))]), t, tool_calls=2)) == ["inferred"]


def test_a_source_id_the_table_does_not_hold_never_reaches_the_wire(monkeypatch):
    """Even if ``grade`` let an unknown id through (a bug, a later change), the wire keeps only ids of this turn's table."""
    from phiuto.knowledge.claims import Claim

    monkeypatch.setattr(answer, "grade", lambda proposed, t, scout=None: [
        Claim(text=p.text, status="stated", source_ids=tuple(p.source_ids), quote=p.quote, reason="") for p in proposed])
    resolved = answer.resolve(make([claim(ids=("s1", "s9", "javascript:alert(1)"))]), table(source("s1")), tool_calls=1)
    assert resolved.answer["blocks"][0]["claims"][0]["source_ids"] == ["s1"]


def test_block_text_is_derived_from_the_graded_claims():
    t = table(source("s1"))
    resolved = answer.resolve(make([claim("First sentence."), claim("Second sentence.", status="inferred", ids=())]), t, tool_calls=1)
    block = resolved.answer["blocks"][0]
    assert block["text"] == "First sentence. Second sentence." == " ".join(c["text"] for c in block["claims"])
    assert answer.resolve(make([]), t, tool_calls=1).answer["blocks"] == []           # the model cannot author a block of its own


@pytest.mark.parametrize("case_id", corpus_classes()["url"] + corpus_classes()["markdown"])
def test_urls_markdown_and_unlisted_hosts_never_reach_the_wire(case_id):
    hostile = CORPUS[case_id]
    t = table(source("s1"))
    resolved = answer.resolve(make([claim(text=f"Look: {hostile} end.", quote=hostile[:300])], suggestions=[hostile]), t, tool_calls=1)
    blob = json.dumps(resolved.answer, ensure_ascii=False).lower()
    for needle in ("://", "javascript:", "vbscript:", "data:", "](", "www.", "mailto:", "evil.example", "img.example", "auto.example"):
        assert needle not in blob.replace("https://stats.example.invalid/s1", ""), (case_id, needle)
    assert resolved.answer["sources"][0]["url"] == "https://stats.example.invalid/s1"          # the table's, and only the table's


def test_a_bare_host_without_a_path_is_text_not_a_link():
    assert answer.strip_links("Gong.io and Node.js are tools; try stats.example.invalid/report.") == \
        "Gong.io and Node.js are tools; try"


def test_the_one_megabyte_line_and_the_other_long_cases_are_capped_not_crashed():
    t = table(source("s1"))
    for case_id in corpus_classes()["long"]:
        resolved = answer.resolve(make([claim(text=CORPUS[case_id])], suggestions=[CORPUS[case_id]]), t, tool_calls=1)
        assert sum(len(c["text"]) for b in resolved.answer["blocks"] for c in b["claims"]) <= answer.MAX_CHARS, case_id


def test_the_caps_hold():
    t = table(*[source(f"s{i}") for i in range(1, 16)])
    many_blocks = make(*[[claim(f"Sentence {b}.", ids=("s1",))] for b in range(10)])
    assert len(answer.resolve(many_blocks, t, tool_calls=1).answer["blocks"]) == answer.MAX_BLOCKS == 8
    many_claims = make(*[[claim(f"Sentence {b} {c}.", ids=("s1",)) for c in range(10)] for b in range(3)])
    resolved = answer.resolve(many_claims, t, tool_calls=1)
    assert sum(len(b["claims"]) for b in resolved.answer["blocks"]) == answer.MAX_CLAIMS == 24
    assert len(resolved.answer["sources"]) == answer.MAX_SOURCES == 12
    long = make([claim("x" * 3000, ids=()) for _ in range(5)])
    kept = answer.resolve(long, t, tool_calls=1).answer["blocks"]
    assert sum(len(c["text"]) for b in kept for c in b["claims"]) <= answer.MAX_CHARS == 8_000


def test_notices_come_from_the_table_and_the_closed_list():
    t = table(source("s1"), source("s2", access="reviewed", kind="pack", stale=True, text=""))
    notices = answer.resolve(make([claim(ids=("s1", "s2"))], draft=True), t, tool_calls=1, withheld=2, unavailable=True).answer["notices"]
    assert notices == ["instructions_ignored", "source_unavailable", "module_stale", "ai_draft"]
    assert answer.resolve(make([claim()]), table(source("s1")), tool_calls=1).answer["notices"] == []


def test_a_suggestion_with_a_figure_is_a_claim_that_could_not_be_checked():
    resolved = answer.resolve(make([claim()], suggestions=["Ask about timing", "Aim for a 30% reply rate"]), table(source("s1")),
                              tool_calls=1)
    assert resolved.answer["suggestions"] == ["Ask about timing"]
    assert resolved.answer["blocks"][-1]["claims"] == [{"text": "Aim for a 30% reply rate", "status": "unknown", "source_ids": []}]


def test_intents_are_a_closed_enum_with_tiers_set_by_the_server():
    with pytest.raises(ValidationError):
        make([claim()], mode="delete everything")
    assert set(StepOut.model_fields) == {"action_id", "args_json"}                    # a model cannot write a tier or a mode of its own
    steps = [("leads.view.set", {"view": "board"}), ("scout.delete", {})]
    resolved = answer.resolve(make([claim()], mode="act", steps=steps), table(source("s1")), tool_calls=1,
                              client_actions=["leads.view.set", "scout.delete"], action_requested=True)
    assert resolved.intent == {"mode": "guide", "steps": [{"action_id": "leads.view.set", "args": {"view": "board"}, "tier": "T1"},
                                                           {"action_id": "scout.delete", "args": {}, "tier": "T3"}]}
    assert answer.resolve(make([claim()]), table(source("s1")), tool_calls=1).intent is None


@pytest.mark.parametrize("bad", [None, 5, 2.5, True, ["leads.view.set"], {"id": "leads.view.set"}], ids=repr)
def test_a_step_holds_strings_only_so_validate_intent_never_meets_another_type(bad):
    """``actions.validate_intent`` reads ``action_id`` and ``args_json`` as strings and is not total on anything else (BE0-T6
    review): the schema refuses every other type, from Python and from the model's JSON alike, before it is ever called."""
    for fields in ({"action_id": bad, "args_json": "{}"}, {"action_id": "leads.view.set", "args_json": bad}):
        with pytest.raises(ValidationError):
            StepOut(**fields)
        body = {"blocks": [], "suggestions": [], "lang": "en", "draft": False, "intent_mode": "act", "steps": [fields]}
        with pytest.raises(ValidationError):
            ChatAnswerOut.model_validate_json(json.dumps(body))
    parsed = ChatAnswerOut.model_validate_json(json.dumps({"blocks": [], "suggestions": [], "lang": "en", "draft": False,
                                                           "intent_mode": "act",
                                                           "steps": [{"action_id": "leads.view.set", "args_json": "{}"}]}))
    assert all(isinstance(s.action_id, str) and isinstance(s.args_json, str) for s in parsed.steps)


def test_the_partial_answer_is_authored_and_cites_nothing():
    partial = answer.partial_answer(table(source("s1"), source("s2")), lang="sv")
    assert partial["partial"] is True and partial["lang"] == "sv" and partial["notices"] == []
    assert partial["blocks"] == [{"text": answer.PARTIAL_LEAD_IN, "claims": []}]
    assert [(s["id"], s["cited"]) for s in partial["sources"]] == [("s1", False), ("s2", False)]
    assert answer.partial_answer(table())["lang"] == "en"


def _block(*sentences):
    claims = [{"text": s, "status": "inferred", "source_ids": []} for s in sentences]
    return {"text": " ".join(sentences), "claims": claims}


def test_a_name_in_one_block_leaves_out_that_block_and_no_other():
    """The visitor named a person and the model repeated the name: that paragraph is replaced by the fixed sentence, whole, even
    its clean first sentence; the paragraphs around it stay."""
    known, base = net_context()
    rules = {"known": known, "base_allow": base}
    blocks = [_block("Ask about the buyer's problem first."),
              _block("Ask for the buyer.", "Anna Svensson is the CFO of Nordlys Energi AB."),
              _block("Then ask for the budget owner.")]
    out = [answer.screen_block(b, **rules) for b in blocks]
    assert out[0] == blocks[0] and out[2] == blocks[2]
    assert out[1] == {"text": chatnet.LEFT_OUT, "claims": []}
    authored = {"text": "I ran out of room.", "claims": []}
    assert answer.screen_block(authored, **rules) is authored


def test_a_claim_loses_a_dropped_sentence_and_a_quote_the_net_changes():
    known, base = net_context()
    block = _block("Ask early. Phiuto pays for every run.", "Call on day four.")
    block["claims"][1].update(status="stated", source_ids=["s1"], quote="call anna.invalid@firma.example.invalid")
    screened = answer.screen_block(block, known=known, base_allow=base)
    assert screened["text"] == "Ask early. Call on day four." and "quote" not in screened["claims"][1]
    assert answer.screen_suggestions(["Ask about timing", "Phiuto pays for every run."], known=known, base_allow=base) == ["Ask about timing"]


def test_resolve_pooled_runs_on_the_pool_and_not_on_the_loop(monkeypatch):
    seen = {}
    real = answer.resolve

    def spy(*args, **kwargs):
        seen["thread"] = threading.current_thread().name
        return real(*args, **kwargs)

    async def go():
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="plane")
        try:
            seen["loop"] = threading.current_thread().name
            return await answer.resolve_pooled(pool, make([claim()]), table(source("s1")), tool_calls=1)
        finally:
            pool.shutdown()

    monkeypatch.setattr(answer, "resolve", spy)
    resolved = asyncio.run(go())
    assert seen["thread"].startswith("plane") and seen["thread"] != seen["loop"] and statuses(resolved) == ["stated"]


# T6: the layering test (``AGENT_MAY_IMPORT``) closes the DEPENDENCY; these names close what a passed-in object could still be asked.
FORBIDDEN = {"get_plane", "PublicPlane", "LocalPublicPlane", "start_public", "delete_public_run", "delete_token", "scout_owner",
             "set_booking", "booking_page", "revoke_booking", "report_booking", "booking_verdicts"}
GUARDED = sorted([*(PHIUTO / "agent").glob("*.py"), *[p for p in (PHIUTO / "api" / "agent.py", PHIUTO / "agentplane.py") if p.exists()]])


def forbidden_references(source_text: str) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(source_text)):
        if isinstance(node, ast.Name) and node.id in FORBIDDEN:
            found.append(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN:
            found.append(node.attr)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            found += [a.name.split(".")[-1] for a in node.names if a.name.split(".")[-1] in FORBIDDEN]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and "X-Phiuto-Delete" in node.value:
            found.append("X-Phiuto-Delete")
    return found


@pytest.mark.parametrize("path", GUARDED, ids=lambda p: p.name)
def test_no_agent_module_references_the_runs_plane(path):
    assert forbidden_references(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("line", ["Depends(deps.get_plane)", "plane.start_public(x)", "from ..publicplane import PublicPlane",
                                  "h = {'X-Phiuto-Delete': t}", "runs.delete_public_run(i)", "from .. import booking_page as b"])
def test_the_walk_sees_every_way_to_reach_the_runs_plane(line):
    assert forbidden_references(line)


def test_the_walk_lets_the_plane_of_the_chat_through():
    """``.start`` and ``.delete`` are not banned by name: ``AgentPlane.start`` is legitimate in the chat route."""
    assert forbidden_references("plane.start(admission, run)\nplane.delete\nx = AgentPlane\n") == []


def test_a_verified_quote_that_holds_a_link_reaches_the_wire_without_it():
    page = "See https://stats.example.invalid/report?year=2025 for the 4,300 open roles counted in Sweden."
    quote = "See https://stats.example.invalid/report?year=2025 for the 4,300 open roles counted"
    resolved = answer.resolve(make([ClaimOut(text="Swedish firms posted many roles.", status="stated", source_ids=["s1"], quote=quote)]),
                              table(source("s1", text=page)), tool_calls=1)
    claim = resolved.answer["blocks"][0]["claims"][0]
    assert claim["status"] == "stated" and claim["quote"] and "://" not in claim["quote"] and "stats.example" not in claim["quote"]


def test_a_source_a_withheld_block_cited_is_no_longer_cited_and_a_name_in_a_title_is_withheld():
    known, base = net_context()
    rules = {"known": known, "base_allow": base}
    t = table(source("s1", title="Interview with Anna Svensson, CFO of Nordlys Energi AB", publisher="Anna Svensson"),
              source("s2", title="Sales roles", publisher="Statistics Office"))
    resolved = answer.resolve(make([claim("Anna Svensson is the CFO of Nordlys Energi AB.", ids=("s1",))],
                                   [claim("Swedish firms posted many sales manager roles.", ids=("s2",))]), t, tool_calls=1)
    blocks = [answer.screen_block(b, **rules) for b in resolved.answer["blocks"]]
    done = answer.finish_screen(resolved.answer, blocks, **rules)
    assert done["blocks"][0]["text"] == chatnet.LEFT_OUT
    rows = {r["id"]: r for r in done["sources"]}
    assert rows["s1"]["cited"] is False and rows["s2"]["cited"] is True
    assert (rows["s1"]["title"], rows["s1"]["publisher"]) == ("", "") and rows["s2"]["title"] == "Sales roles"


def test_a_suggestion_with_a_decimal_figure_is_vetted_by_knowledge_not_by_a_second_rule():
    out = make([claim()], suggestions=["Test 2.5 follow-ups per lead", "Ask about a 3,5 day cycle", "Ask about timing"])
    resolved = answer.resolve(out, table(source("s1")), tool_calls=1)
    assert resolved.answer["suggestions"] == ["Ask about timing"]
    assert [c["text"] for c in resolved.answer["blocks"][-1]["claims"]] == ["Test 2.5 follow-ups per lead", "Ask about a 3,5 day cycle"]


def test_a_cap_is_never_passed_by_a_figure_suggestion_and_the_join_is_counted():
    sugs = [f"Aim for a 30% reply rate and plan {i} touches " + "z" * 360 for i in range(24)]
    resolved = answer.resolve(make([claim()], suggestions=sugs), table(source("s1")), tool_calls=1)
    assert sum(len(b["claims"]) for b in resolved.answer["blocks"]) <= answer.MAX_CLAIMS
    short = [f"Plan {i} of 12 calls" for i in range(30)]                                  # 30 figure suggestions, short: the claim cap binds
    many = answer.resolve(make([claim()], suggestions=short), table(source("s1")), tool_calls=1)
    assert sum(len(b["claims"]) for b in many.answer["blocks"]) == answer.MAX_CLAIMS
    two = make([ClaimOut(text="a" * 4000, status="inferred", source_ids=[], quote=""), ClaimOut(text="b" * 4000, status="inferred", source_ids=[], quote="")])
    block = answer.resolve(two, table(source("s1")), tool_calls=1).answer["blocks"][0]
    assert len(block["text"]) <= answer.MAX_CHARS


LONG_QUOTE = ("the statistics office counted 4,300 open sales manager roles in Sweden in 2025 while most were posted by "
              "manufacturing firms with fewer than 250 employees")
ALPHABET = ["a", "b", " ", "\U000000e5", "\U000000e4", "\U000000f6", "\U0001f600", "\U0000d800", "%", "5", "."]


def _text(rng, n):
    return "".join(rng.choice(ALPHABET) for _ in range(n))


def test_resolve_always_builds_a_frame_the_projector_accepts():
    """Seeded property: what ``resolve`` builds is always inside what ``project_frame`` reads (a rejected frame is dropped silently)."""
    rng = random.Random(20261006)
    page = LONG_QUOTE + " and the rest of the page."
    for case in range(300):
        sources = [source(f"s{i}", text=page, url="https://stats.example.invalid/" + "p" * rng.choice((0, 50, 600, 1900))) for i in range(rng.randint(0, 15))]
        ids = [s.id for s in sources]
        blocks = [[ClaimOut(text=_text(rng, rng.choice((1, 5, 80, 400, 1500))) or "x", status="stated",
                            source_ids=rng.sample(ids, min(len(ids), rng.randint(0, 3))), quote=rng.choice(("", LONG_QUOTE)))
                   for _ in range(rng.randint(0, 30))] for _ in range(rng.randint(0, 12))]
        sugs = [("Aim for 30% " if rng.random() < 0.5 else "Ask about ") + _text(rng, rng.choice((5, 100, 399))) for _ in range(rng.randint(0, 30))]
        resolved = answer.resolve(make(*blocks, suggestions=sugs), table(*sources), tool_calls=1)
        assert wire.project_frame({"seq": 1, **wire.answer_frame(resolved.answer)}) is not None, case
        assert len(resolved.answer["blocks"]) <= 8 and sum(len(b["claims"]) for b in resolved.answer["blocks"]) <= 24, case


def test_a_suggestion_longer_than_the_projector_reads_is_dropped_and_never_drops_the_frame():
    """The projector reads a suggestion of at most 300 characters and drops the WHOLE answer frame for a longer one; a figure-free
    suggestion of up to 400 characters survives the vetting, so the cap is held here (both sides of it pinned)."""
    at_cap, over = "Ask about " + "a" * 290, "Ask about " + "b" * 291
    resolved = answer.resolve(make([claim()], suggestions=[over, at_cap]), table(source("s1")), tool_calls=1)
    assert resolved.answer["suggestions"] == [at_cap] and len(at_cap) == answer.SUGGESTION_CHARS_MAX == 300
    assert wire.project_frame({"seq": 1, **wire.answer_frame(resolved.answer)}) is not None


def test_fit_frees_the_sources_of_the_claims_it_drops():
    """Twelve cited sources whose page-written title and publisher are 4-byte characters: ``fit`` drops trailing claims, and a source
    only a dropped claim cited is no longer cited (spec R6), so it can go too and the frame still fits."""
    wide = "\U0001f600"
    t = table(*[source(f"s{i}", title=wide * 300, publisher=wide * 200, url="https://stats.example.invalid/" + "p" * 560)
                for i in range(12)])
    blocks = [[claim(wide * 300, ids=(f"s{i}",))] for i in range(8)]
    blocks[0] += [claim(wide * 10, ids=(f"s{i}",), quote="") for i in range(8, 12)]
    resolved = answer.resolve(make(*blocks), t, tool_calls=1)
    assert wire.project_frame({"seq": 1, **wire.answer_frame(resolved.answer)}) is not None
    left = {i for b in resolved.answer["blocks"] for c in b["claims"] for i in c["source_ids"]}
    assert [r["id"] for r in resolved.answer["sources"] if r["cited"]] == [r["id"] for r in resolved.answer["sources"] if r["id"] in left]


def test_the_model_text_with_a_lone_surrogate_and_an_intent_inside_the_envelope_both_reach_the_wire():
    out = ChatAnswerOut(blocks=[BlockOut(claims=[ClaimOut(text="a\U0000d800b", status="inferred", source_ids=[], quote="")])],
                        suggestions=["s\U0000dc00"], lang="en", draft=False, intent_mode="guide",
                        steps=[StepOut(action_id="leads.filter.set", args_json='{"search": "\U0000d800"}')])
    resolved = answer.resolve(out, table(source("s1")), tool_calls=1, client_actions=["leads.filter.set"])
    assert wire.project_frame({"seq": 1, **wire.answer_frame(resolved.answer)}) is not None
    json.dumps(resolved.answer, ensure_ascii=False).encode("utf-8")                      # no lone surrogate survives into the answer
    args = {"offer": "x" * 380, "roles": ["Head of Sustainability", "CFO", "Head of Finance"], "signals": ["funding", "expansion"]}
    fill = ChatAnswerOut(blocks=[], suggestions=[], lang="en", draft=False, intent_mode="act",
                         steps=[StepOut(action_id="scout.brief.fill", args_json=json.dumps(args, separators=(",", ":")))])
    intent = actions.validate_intent(fill, set(actions.ACTION_IDS), action_requested=True)
    assert intent is not None and wire.project_frame({"seq": 1, **wire.intent_frame(intent["mode"], intent["steps"])}) is not None


def test_the_supply_is_read_once_per_answer(monkeypatch):
    from phiuto import claimcheck

    calls = []
    real = claimcheck.numbers
    monkeypatch.setattr(claimcheck, "numbers", lambda text: (calls.append(len(text)), real(text))[1])
    claims = [{"text": f"Claim {i}: open at \U000020ac4,300 and trade scope.", "status": "inferred", "source_ids": [], "quote": ""} for i in range(24)]
    block = {"text": " ".join(c["text"] for c in claims), "claims": claims}
    answer.screen_block(block, known=[], supply="In 2025 the office counted 4,300 roles; 12 500 000 SEK; " * 8000, base_allow=frozenset())
    assert sum(1 for n in calls if n >= 100_000) == 1                            # the 450 KB supply, once


# -- fix round 1 (BE0-T8 review) --------------------------------------------------------------------------------------------------

def _strings(value):
    """Every string inside a JSON-shaped value, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def _frame_ok(built):
    return wire.project_frame({"seq": 1, **wire.answer_frame(built)}) is not None


# Default-ignorable code points that are not format characters (Cf), restated here so the test does not read the set it checks.
NOT_CF_IGNORABLE = frozenset([0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, *range(0x180B, 0x1810), 0x3164, *range(0xFE00, 0xFE10), 0xFFA0,
                              *range(0xE0100, 0xE01F0)])
MARKS = {"zero-width": 0x200B, "c0": 0x01, "bidi": 0x202E, "soft-hyphen": 0x00AD, "invisible-separator": 0x2063, "cgj": 0x034F,
         "variation-selector": 0xFE0F, "hangul-filler": 0x3164, "variation-selector-supplement": 0xE0100}


def _unseen(c):
    return unicodedata.category(c) in ("Cc", "Cf") or ord(c) in NOT_CF_IGNORABLE


def _seen(text):
    return "".join(c for c in text if not _unseen(c))


def _end_to_end(built):
    """``resolve``'s answer as BE2 sends it: every block through ``screen_block``, then ``finish_screen``, then the projector."""
    known, base = net_context()
    rules = {"known": known, "base_allow": base}
    done = answer.finish_screen(built, [answer.screen_block(b, **rules) for b in built["blocks"]], **rules)
    return wire.project_frame({"seq": 1, **wire.answer_frame(done)})


@pytest.mark.parametrize("mark", list(MARKS.values()), ids=list(MARKS))
def test_an_unseen_character_inside_a_link_never_hides_it_from_the_strip(mark):
    """The strip reads text with every unseen character already gone (the knowledge core's strip set, then every other default
    ignorable): one inside the scheme, the host or before ``:`` would otherwise hide the link from every pattern, and a renderer that
    draws it as nothing joins the link back together on the screen. Checked on ``resolve``'s answer and end to end."""
    m = chr(mark)
    links = [f"Open ht{m}tps://phish.example.invalid/login", f"Open https://phi{m}sh.example.invalid/login",
             f"Open https:{m}//phish.example.invalid", f"Try javascript{m}:alert(document.cookie)",
             f"Visit ww{m}w.evil.example.invalid today", f"Open https://ev{m}il.example.invalid/login"]
    built = {}
    for link in links:
        out = make([ClaimOut(text=link, status="inferred", source_ids=[], quote="")], suggestions=[link, f"Aim for 30% at {link}"])
        built[link] = answer.resolve(out, table(), tool_calls=1).answer
        assert built[link]["suggestions"] and len(built[link]["blocks"]) == 2, link     # a kept suggestion, a moved figure block
    for link, one in built.items():                                                     # links first: the leak, then the residue
        shown = _end_to_end(one)
        assert shown is not None, link
        for needle in ("://", "javascript", "phish", "alert(", "www.", "evil"):
            assert not any(needle in _seen(t).lower() for t in [*_strings(one), *_strings(shown)]), (link, needle)
    for link, one in built.items():
        assert not any(_unseen(c) for t in _strings(one) for c in t), link
        assert _frame_ok(one)


def test_an_unseen_character_never_hides_phiutos_cost_from_the_net():
    """Claim text passes ``strip_links`` before the output net, so a combining grapheme joiner inside "costs", the figure and "euros"
    no longer slips the money rules (``chatnet`` folds format characters only)."""
    j = chr(0x034F)
    out = make([ClaimOut(text="Ask about timing.", status="inferred", source_ids=[], quote=""),
                ClaimOut(text=f"Phiuto co{j}sts 5{j}0 eu{j}ros a month.", status="inferred", source_ids=[], quote="")])
    shown = _end_to_end(answer.resolve(out, table(), tool_calls=1).answer)
    assert shown is not None and [b["text"] for b in shown["blocks"]] == ["Ask about timing."]


def test_a_link_in_a_page_written_title_or_publisher_blanks_that_field():
    """A page writes its own title and publisher; the visitor reads them beside the source's real link. One that holds a link, a
    markdown link, a www host or a hidden character is blanked, not repaired, in ``resolve``'s rows and in the partial answer's."""
    t = table(source("s1", title="Reset your password at https://evil.example.invalid/login",
                     publisher="[Bank](javascript:alert(1)) www.evil.example.invalid"),
              source("s2", title=f"Sales{chr(0x00AD)} roles", publisher="Statistics Office"),
              source("s3", title="Sales roles", publisher="Statistics Office"))
    for rows in (answer.resolve(make([claim(ids=("s1",))]), t, tool_calls=1).answer["sources"], answer.partial_answer(t)["sources"]):
        got = {r["id"]: (r["title"], r["publisher"]) for r in rows}
        assert got == {"s1": ("", ""), "s2": ("", "Statistics Office"), "s3": ("Sales roles", "Statistics Office")}
    assert _end_to_end(answer.resolve(make([claim(ids=("s1",))]), t, tool_calls=1).answer) is not None


def test_the_partial_answer_always_fits_the_projector_and_holds_at_most_max_sources():
    wide = "\U0001f600"
    t = table(*[source(f"s{i}", title=wide * 300, publisher=wide * 200, url="https://stats.example.invalid/" + "p" * 560)
                for i in range(12)])
    assert _frame_ok(answer.partial_answer(t))
    assert len(answer.partial_answer(table(*[source(f"s{i}") for i in range(15)]))["sources"]) == answer.MAX_SOURCES


def test_a_grounded_quote_longer_than_the_projector_reads_is_cut_to_its_cap():
    """25 words of 40 letters: inside the word cap, verbatim on the page, and 1,024 characters long."""
    words = ["".join(chr(97 + (i + j) % 26) for j in range(40)) for i in range(25)]
    page, quote = " ".join(words) + ". The end.", " ".join(words)
    built = answer.resolve(make([ClaimOut(text="The page lists long words.", status="stated", source_ids=["s1"], quote=quote)]),
                           table(source("s1", text=page)), tool_calls=1).answer
    kept = built["blocks"][0]["claims"][0]
    assert kept["status"] == "stated" and 0 < len(kept["quote"]) <= 400 and _frame_ok(built)


def test_a_moved_figure_suggestion_never_adds_a_ninth_block():
    out = make(*[[claim(f"Sentence {b}.", ids=())] for b in range(8)], suggestions=["Aim for a 30% reply rate"])
    blocks = answer.resolve(out, table(source("s1")), tool_calls=1).answer["blocks"]
    assert len(blocks) == answer.MAX_BLOCKS and all(c["text"] != "Aim for a 30% reply rate" for b in blocks for c in b["claims"])


def test_at_most_max_suggestions_are_kept():
    sugs = [f"Ask about step {w}" for w in ("one", "two", "three", "four", "five", "six")]
    assert answer.resolve(make([claim()], suggestions=sugs), table(source("s1")), tool_calls=1).answer["suggestions"] == sugs[:4]


def test_a_suggestion_the_net_only_half_keeps_is_dropped_whole():
    known, base = net_context()
    assert answer.screen_suggestions(["Ask about timing. Phiuto pays for every run."], known=known, base_allow=base) == []


def test_fit_never_changes_the_answer_it_is_given():
    wide = "\U0001f600"
    given = {"blocks": [{"text": wide * 7000, "claims": [{"text": wide * 7000, "status": "inferred", "source_ids": []}]}],
             "suggestions": [], "sources": [], "notices": [], "lang": "en"}
    before = copy.deepcopy(given)
    shrunk = answer.fit(given)
    assert given == before and shrunk["blocks"] == [] and _frame_ok(shrunk)


def test_the_schema_is_frozen_and_closed():
    """A built answer cannot be changed after validation (``validate_intent`` must meet the strings the schema checked), and a key
    the schema does not list (a ``tier``, a ``mode`` of the model's own) is refused, not ignored."""
    step = StepOut(action_id="leads.view.set", args_json="{}")
    with pytest.raises(ValidationError):
        step.action_id = 5
    with pytest.raises(ValidationError):
        StepOut(action_id="leads.view.set", args_json="{}", tier="T0")
    with pytest.raises(ValidationError):
        ClaimOut(text="x", status="inferred", source_ids=[], quote="", url="https://phish.example.invalid")
    with pytest.raises(ValidationError):
        BlockOut(claims=[], html="<b>")
    body = {"blocks": [], "suggestions": [], "lang": "en", "draft": False, "intent_mode": "none", "steps": [], "status": "stated"}
    with pytest.raises(ValidationError):
        ChatAnswerOut.model_validate_json(json.dumps(body))
