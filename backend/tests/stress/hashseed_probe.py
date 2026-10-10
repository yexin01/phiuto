"""Prints, as one JSON document, what the W1 functions return for a fixed set of inputs: ``test_stress_hashseed.py`` runs
it under several ``PYTHONHASHSEED`` values and compares the bytes (PY-13, master principle 6).

Run from ``backend/``: ``python -B -m tests.stress.hashseed_probe``. Every output is a list, a string or a number, never
a set or a frozenset printed in its iteration order (that order is the hash seed's business, not a defect); floats are
printed with ``repr`` so a difference in the last bit shows. No file is written; the handbook is read like any test.
"""

from __future__ import annotations

import json
from typing import Any

from phiuto.agent import actions, answer, chatnet, wire
from phiuto.agent.answer import BlockOut, ChatAnswerOut, ClaimOut, StepOut
from phiuto.knowledge import Knowledge
from phiuto.knowledge.claims import ProposedClaim, grade
from phiuto.knowledge.sources import Source, SourceTable, fence
from tests.agent_tables import QUOTE, source, table
from tests.stress.fuzz import Fuzz
from tests.test_public_mode import public_config

QUESTIONS = ("What is Phiuto?", "What is a lead?", "Do I need an API key?", "Who pays for this?", "Vad kostar det?",
             "How do I export my leads?", "show me the filters", "What does the evidence drawer show?",
             "How long is my scout kept?", "Is it free?", "What can a scout not do?", "price")


def _long_queries() -> list[str]:
    """Queries of more than ``QUERY_MAX_TERMS`` distinct terms drawn from the handbook's own words: which 64 terms are
    weighed, and the order their scores are summed in, must not depend on the hash seed."""
    knowledge = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)
    words = sorted({w.strip(".,;:()").lower() for e in knowledge.handbook.entries for w in e.text_en.split() if len(w) > 4})
    stream = Fuzz("hashseed_queries", seed=1)
    return [" ".join(stream.pick(words) for _ in range(120)) for _ in range(6)]


def _resolved() -> Any:
    out = ChatAnswerOut(blocks=[BlockOut(claims=[ClaimOut(text="Sweden had 4,300 open roles in 2025.", status="stated", source_ids=["s1", "s2"],
                                                         quote=QUOTE), ClaimOut(text="Ask the CFO first.", status="unknown", source_ids=[], quote="")])],
                        suggestions=["Ask about timing", "What grew 30% last year?"], lang="en", draft=True, intent_mode="act",
                        steps=[StepOut(action_id="leads.filter.set", args_json='{"search": "Acme Industrial"}')])
    resolved = answer.resolve(out, table(source("s1"), source("s2", tier="unreviewed"), source("s3")), tool_calls=1,
                              client_actions=sorted(actions.ACTION_IDS), action_requested=True, known=["Acme Industrial AB"])
    return {"answer": resolved.answer, "intent": resolved.intent}


def probe() -> dict[str, Any]:
    """Every output the comparison reads."""
    knowledge = Knowledge(public_config(), chat_buffer_minutes=5, include_draft=True)
    static = [(a.source_id, a.closed, a.kind, repr(a.coverage)) if a else None for a in map(knowledge.static_answer, QUESTIONS)]
    index = knowledge.handbook.index
    searches = [[(h.id, repr(h.score), repr(h.coverage), h.matched) for h in index.search(q, limit=28)] for q in (*QUESTIONS, *_long_queries())]
    body = wire.parse_chat_body({"message": "Show the leads", "actions": sorted(actions.ACTION_IDS, reverse=True),
                                 "screen": {"board": {k: 1 for k in reversed(wire.SCREEN_KEYS["board"])}, "route": "run", "ui": {"nav_open": True}}})
    sources = SourceTable()
    sources.add(Source(id="s1", kind="page", tier="B", access="read", authors=("Ann Author", "Bo Byline", "Ann Author"), publisher="Stats",
                       title="Roles", text=QUOTE))
    claims = grade([ProposedClaim("Sweden had 4,300 open roles.", ("s1", "s9", "s1"), QUOTE)], sources)
    net = chatnet.public_chat_text("Phiuto runs on OpenAI. Mira Holmqvist wrote it. Ask Acme Industrial about price.", known=["Acme Industrial AB"])
    return {"static": static, "searches": searches, "screen": body.screen, "actions": list(body.actions), "grade": [repr(c) for c in claims],
            "bylines": list(sources.bylines()), "net": net, "fence": fence(sources["s1"], "line one\nline two"), "resolved": _resolved(),
            "entries": [e.id for e in knowledge.handbook.entries]}


if __name__ == "__main__":
    print(json.dumps(probe(), sort_keys=False, ensure_ascii=True))
