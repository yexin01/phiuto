"""The output net and answer resolution under hostile model output: ``agent.chatnet`` and ``agent.answer`` (BE0) over
the knowledge core's ``SourceTable`` (K0a).

Rules: ST-03 (the net keeps whole input sentences in order and is idempotent; ``resolve`` keeps closed statuses, held
ids, derived block text and strict UTF-8 whatever the model wrote; the pipeline ``resolve`` -> ``screen_block`` ->
``finish_screen`` leaves ``cited`` true exactly for the ids a final claim names, spec R6), ST-04 (ratios in the text,
the known list and the supply), PY-15 (the supply cap is read first). BE0 already holds the projector property of
``resolve`` and a fixed benign corpus; these add a generated benign corpus with a named false-positive budget.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from phiuto import claimcheck
from phiuto.agent import actions, answer, chatnet, wire
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut, StepOut
from phiuto.knowledge.limits import AUTHORS_PER_SOURCE_MAX
from phiuto.knowledge.sources import Source, SourceTable
from tests.agent_tables import QUOTE, source, table
from tests.stress.fuzz import LINEAR_RATIO_MAX, Fuzz, cpu_ratio, scaled

FALSE_POSITIVE_BUDGET = 0.01      # [S] share of harmless generated answers the net may alter; 0 of 3,000 measured 2026-10-07
CAP_RATIO_MAX = 1.5               # [S] work past a cap is never read, so 4x the input past it costs about the same

OPENERS = ("Ask", "Start with", "Lead with", "Open with", "Close with", "Follow up with")
ROLES = ("the buyer", "the Head of Procurement", "the CFO", "the operations lead", "their finance team", "a new champion")
TOPICS = ("the budget", "the price", "the timeline", "the renewal date", "the cost of doing nothing", "their current supplier",
          "the pilot scope", "the contract length", "the approval process", "the main risk", "a discount for a longer term")
GENERIC = ("The platform you pick", "The service they use today", "Each run of their process", "The engine they bought last year",
           "Today's budget meeting")
VERBS = ("should fit their CRM before you discuss", "rarely changes", "often decides", "can shape", "usually comes before")
WHEN = ("in 2025", "within 30 days", "for 12 months", "by 15%", "in the first quarter", "")


def _harmless_sentence(stream: Fuzz) -> str:
    """One sales-craft sentence with no person, no Phiuto subject, no euro amount and no provider word; a quarter of them
    put a generic subject ("the platform", "a run") beside a cost word, which the net must leave alone."""
    roll = stream.rng.random()
    if roll < 0.35:
        return f"{stream.pick(OPENERS)} {stream.pick(TOPICS)} when you meet {stream.pick(ROLES)} {stream.pick(WHEN)}".strip() + "."
    if roll < 0.6:
        return f"{stream.pick(GENERIC)} {stream.pick(VERBS)} {stream.pick(TOPICS)}."
    if roll < 0.8:
        return f"Ask {stream.pick(ROLES)} how {stream.pick(TOPICS)} is set {stream.pick(WHEN)}".strip() + "."
    return f"If {stream.pick(ROLES)} raises {stream.pick(TOPICS)}, ask what changed {stream.pick(WHEN)}".strip() + "."


def test_the_net_alters_at_most_a_budgeted_share_of_harmless_sales_answers() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: the generic-subject rule of ``SELF`` reads any cost word, ``_COSTW``, instead
    of a currency word, ``_CURRENCY``: 224 of 1,000 answers altered)."""
    stream = Fuzz("harmless_answers")
    total = scaled(1_000)
    altered = [text for text in (" ".join(_harmless_sentence(stream) for _ in range(stream.rng.randint(1, 4))) for _ in range(total))
               if chatnet.public_chat_text(text) != text]
    assert len(altered) <= FALSE_POSITIVE_BUDGET * total, (len(altered), altered[:3])


def test_the_net_keeps_whole_input_sentences_in_order_and_is_idempotent() -> None:
    stream = Fuzz("public_chat_text")
    for i in range(scaled(250)):
        text = " ".join(stream.text(120) if stream.rng.random() < 0.5 else _harmless_sentence(stream) for _ in range(stream.rng.randint(1, 5)))
        out = chatnet.public_chat_text(text, known=["Acme Industrial AB", "Mira Holmqvist"])
        if not out:
            continue
        kept = iter(claimcheck.sentences(text))
        stream.check(all(any(s == t for t in kept) for s in claimcheck.sentences(out)), i, text, "not a subsequence of the input sentences")
        stream.check(chatnet.public_chat_text(out, known=["Acme Industrial AB", "Mira Holmqvist"]) == out, i, text, "not idempotent")


def _known(n: int) -> list[str]:
    return [f"Company{i} Industrial AB" for i in range(n)]


def test_the_net_cost_is_linear_in_the_text_and_in_the_known_list() -> None:
    text = " ".join(_harmless_sentence(Fuzz("net_ratio", seed=9)) for _ in range(40))
    assert cpu_ratio(lambda t: chatnet.public_chat_text(t), lambda n: (text * (n // len(text) + 1))[:n], 2_000) < LINEAR_RATIO_MAX
    assert cpu_ratio(lambda known: chatnet.public_chat_text(text, known=known), _known, 200) < LINEAR_RATIO_MAX


def test_a_supply_four_times_its_cap_costs_what_the_cap_costs() -> None:
    """ST-10's dropped cap. Seen red 2026-10-09 (scratch copy; mutant: ``_fold(text or "")`` without ``[:SUPPLY_MAX]``)."""
    page = "In 2025 the office counted 4,300 roles and 12 500 000 SEK of orders. "
    assert cpu_ratio(chatnet.supply_of, lambda n: (page * (n // len(page) + 1))[:n], chatnet.SUPPLY_MAX) < CAP_RATIO_MAX


# Fixed finding X2-04: ``bylines`` reads at most ``AUTHORS_PER_SOURCE_MAX`` authors of one source, so the net's cost (one scan of
# the text per byline) no longer grows with what one page's metadata lists.
def _bylines_of(n: int) -> list[str]:
    sources = SourceTable()
    sources.register("page", tier="B", access="read", authors=tuple(f"Author{i} Surname{i}" for i in range(n)))
    return list(sources.bylines())


def test_one_source_vouches_at_most_its_author_cap_and_the_net_cost_does_not_grow_past_it() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``bylines`` reads ``source.authors`` without ``[:AUTHORS_PER_SOURCE_MAX]``)."""
    assert len(_bylines_of(10 * AUTHORS_PER_SOURCE_MAX)) <= AUTHORS_PER_SOURCE_MAX + 2          # authors, the publisher and the title
    text = " ".join(_harmless_sentence(Fuzz("bylines_ratio", seed=4)) for _ in range(60))
    assert cpu_ratio(lambda known: chatnet.public_chat_text(text, known=known), _bylines_of, 2_500) < CAP_RATIO_MAX


IDS = ("s1", "s2", "s3", "own:scout", "s99", "", "S1", "s1 ")


def _table_spec(stream: Fuzz) -> list[dict[str, Any]]:
    return [{"source_id": f"s{j}", "tier": stream.pick(("A", "B", "C", "unreviewed")), "access": stream.pick(("read", "reviewed", "snippet")),
             "title": stream.text(40), "publisher": stream.text(30), "url": stream.pick(("https://a.example.invalid/x", stream.text(30))),
             "stale": stream.rng.random() < 0.2} for j in range(1, stream.rng.randint(1, 4))]


def _model_output(stream: Fuzz) -> ChatAnswerOut:
    blocks = [BlockOut(claims=[ClaimOut(text=stream.text(stream.pick((10, 200, 2_000))), status=stream.pick(("stated", "inferred", "unknown")),
                                        source_ids=[stream.pick(IDS) for _ in range(stream.rng.randint(0, 3))],
                                        quote=stream.pick(("", QUOTE, stream.text(80))))
                               for _ in range(stream.rng.randint(0, 6))]) for _ in range(stream.rng.randint(0, 5))]
    steps = [StepOut(action_id=stream.pick(sorted(actions.ACTION_IDS) + ["x"]),
                     args_json=stream.pick(("{}", json.dumps({stream.key(): stream.json_value(2, 3)}), stream.text(40))))
             for _ in range(stream.rng.randint(0, 10))]
    return ChatAnswerOut(blocks=blocks, suggestions=[stream.text(100) for _ in range(stream.rng.randint(0, 6))], lang=stream.pick(("en", "sv")),
                         draft=stream.rng.random() < 0.3, intent_mode=stream.pick(("none", "guide", "act")), steps=steps)


def _check_answer(stream: Fuzz, i: int, out: ChatAnswerOut, body: dict[str, Any], held: dict[str, Source]) -> None:
    json.dumps(body, ensure_ascii=False).encode("utf-8")                       # strict: a lone surrogate would raise
    claims = [c for b in body["blocks"] for c in b["claims"]]
    stream.check(len(body["blocks"]) <= wire.ANSWER_BLOCKS_MAX and len(claims) <= wire.ANSWER_CLAIMS_MAX, i, out, "caps")
    stream.check(all(c["status"] in wire.STATUSES and set(c["source_ids"]) <= set(held) for c in claims), i, out, "status or id")
    stream.check(all(b["text"] == " ".join(c["text"] for c in b["claims"]) for b in body["blocks"] if b["claims"]), i, out, "block text")
    stream.check(not any(c["status"] == "stated" and any(held[x].tier == "unreviewed" for x in c["source_ids"]) for c in claims),
                 i, out, "stated over an unreviewed source")


def test_resolve_and_the_screen_keep_their_invariants_over_hostile_model_output() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: ``strip_links`` without ``drop_surrogates``: ``UnicodeEncodeError``)."""
    stream = Fuzz("resolve")
    for i in range(scaled(40)):
        spec, out = _table_spec(stream), _model_output(stream)
        built = [source(**fields) for fields in spec]
        flags = {"tool_calls": stream.rng.randint(0, 2), "client_actions": sorted(actions.ACTION_IDS),
                 "action_requested": stream.rng.random() < 0.5}
        resolved = answer.resolve(out, table(*built), **flags)
        again = answer.resolve(out, table(*[source(**fields) for fields in spec]), **flags)
        stream.check(again == resolved, i, out, "not deterministic")
        _check_answer(stream, i, out, resolved.answer, {s.id: s for s in built})
        blocks = [answer.screen_block(b, known=["Acme Industrial AB"]) for b in resolved.answer["blocks"]]
        final = answer.finish_screen(resolved.answer, blocks, known=["Acme Industrial AB"])
        named = {x for b in final["blocks"] for c in b["claims"] for x in c["source_ids"]}
        stream.check(all(row["cited"] == (row["id"] in named) for row in final["sources"]), i, out, "cited is not exactly the named ids")
        if resolved.intent is not None:
            steps = resolved.intent["steps"]
            stream.check(len(steps) <= actions.MAX_STEPS and {s["action_id"] for s in steps} <= actions.ACTION_IDS, i, out, "intent")
            stream.check(all(s["tier"] == actions.TABLE[s["action_id"]]["tier"] for s in steps), i, out, "a tier the table did not set")


LINK_SHAPES = ("https://example.invalid/a", "http://example.invalid", "www.example.invalid", "[label](https://example.invalid/a)",
               "![image](https://example.invalid/i.png)", "<https://example.invalid>", "javascript:alert(1)", "ftp://example.invalid/f",
               "[ref][1]", "example.invalid/path")
HIDERS = (0x00AD, 0x034F, 0xFE0F, 0x3164, 0xE0100, 0x200B, 0x200D, 0x2060, 0xFEFF)
LINK_MARKERS = ("://", "www.", "](", "javascript:")


def _hide(stream: Fuzz, shape: str) -> str:
    """``shape`` with one to three default-ignorable characters inserted at random places inside it."""
    for _ in range(stream.rng.randint(0, 3)):
        at = stream.rng.randint(0, len(shape))
        shape = shape[:at] + chr(stream.pick(HIDERS)) + shape[at:]
    return shape


def test_no_link_survives_strip_links_whatever_unseen_characters_hide_inside_it() -> None:
    """Seen red 2026-10-09 (scratch copy; mutant: the ``_SCHEME`` pattern removed from ``strip_links``)."""
    stream = Fuzz("strip_links")
    for i in range(scaled(600)):
        text = " ".join(stream.pick(("ask", "the buyer", "about", "timing")) if stream.rng.random() < 0.4
                        else _hide(stream, stream.pick(LINK_SHAPES)) for _ in range(stream.rng.randint(1, 5)))
        out = answer.strip_links(text)
        stream.check(not any(marker in out for marker in LINK_MARKERS), i, text, "a link survived")
        stream.check(answer.strip_links(out) == out, i, text, "not idempotent")
