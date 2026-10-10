"""The static front door: an answer with no model call (knowledge spec sections 2 and 3, backend step 8a).

``Knowledge.static_answer`` looks at one question and returns a :class:`StaticAnswer` or None. Only an answer whose
``closed`` is true may be served without a model, and ``closed`` is true when the question is short (at most
``SHORT_MAX_TOKENS`` tokens) AND either (a) a closed answer matched, which is exempt from the action check, or (b) the
best handbook entry covers the question above ``STATIC_COVERAGE_MIN`` with evidence (two distinct query terms, or one
that is in the entry's title) AND the question is not Swedish AND it is not an action request. An answer that exists
but is not closed is returned with ``closed=False``: the backend treats it as "a model turn is needed". A question over
``QUESTION_MAX_CHARS`` is ``None`` before any work (a model turn), so one call is linear in a bounded input.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..hosting import Hosting
from . import hygiene
from .closed import QUESTION_MAX_CHARS, SHORT_MAX_TOKENS, ClosedSet, is_action_request, token_count
from .closed import load as load_closed
from .handbook import Handbook
from .handbook import load as load_handbook
from .retrieval import raw_tokens
from .sources import Source, SourceTable, own_id

# [S] calibrated 2026-10-06 offline from tests/fixtures/knowledge/starters.json and the paraphrases in
# test_knowledge_retrieval.py (draft wording; no live run exists); recalibrate whenever an entry's wording changes.
STATIC_COVERAGE_MIN = 0.58
# Function words that are Swedish and are not English words, folded. The handbook has no Swedish text (knowledge spec 3.1),
# so a question with one of them, or sent with the sv hint, is never answered from it: it reaches the model, which
# answers in Swedish. [S] the list; each word was checked against about 120 English questions (no false flag).
SWEDISH_MARKERS = frozenset("jag inte och vad hur vilken vilka vilket eller ska skulle mitt mina min vi ni kan mig".split())
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class StaticAnswer:
    source_id: str          # "own:<entry id>" or "own:<intent>"
    title: str
    text: str
    lang: str               # the language of ``text``: "en" or "sv"
    reviewed_on: str
    closed: bool            # True only when this may be served with no model
    kind: str               # "closed" or "handbook"
    coverage: float         # 1.0 for a closed match, else the best handbook entry's coverage
    held: bool = False      # True when ``text`` is a holding sentence (a draft intent): the backend counts these

    def to_wire(self) -> dict[str, Any]:
        """The wire ``answer`` frame's body (backend section 3): one block of stated claims, one per sentence, all
        citing the one ``own:`` source (tier, cls and access ``own``, host and url empty). ``block.text`` is the
        claims joined, as ``answer.resolve`` derives it for a model answer."""
        sentences = [s for s in _SENTENCE.split(self.text.strip()) if s]
        claims = [{"text": s, "status": "stated", "source_ids": [self.source_id]} for s in sentences]
        table = SourceTable()          # k0a's allow-list builds the twelve keys: one definition, a bad date becomes ""
        table.add(Source(id=self.source_id, kind="handbook", tier="own", cls="own", access="own", title=self.title,
                         publisher="Phiuto", reviewed_on=self.reviewed_on, cited=True))
        return {
            "blocks": [{"text": " ".join(sentences), "claims": claims}],
            "suggestions": [],
            "sources": table.wire_sources(),
            "notices": [],
            "lang": self.lang,
        }


class Knowledge:
    """The knowledge leaf's front door. Built where the backend builds its plane, with the RUNNING ``hosting`` and the
    minutes the chat buffer is held (``agentplane.TURN_TTL_S // 60``, which the backend passes in: this package does
    not import it)."""

    def __init__(self, hosting: Hosting, *, chat_buffer_minutes: int, include_draft: bool = False,
                 handbook_path: Path | None = None, closed_path: Path | None = None,
                 coverage_min: float = STATIC_COVERAGE_MIN) -> None:
        hb_path = {} if handbook_path is None else {"path": handbook_path}
        cl_path = {} if closed_path is None else {"path": closed_path}
        self.handbook: Handbook = load_handbook(hosting, chat_buffer_minutes=chat_buffer_minutes,
                                                include_draft=include_draft, **hb_path)
        self.closed: ClosedSet = load_closed(hosting, chat_buffer_minutes=chat_buffer_minutes,
                                             serve_drafts=include_draft, **cl_path)
        self.coverage_min = coverage_min

    def static_answer(self, question: str, lang: str = "") -> StaticAnswer | None:
        if not isinstance(question, str) or len(question) > QUESTION_MAX_CHARS:
            return None                     # over the cap: a model turn, and no scan of a hostile megabyte
        text = hygiene.normalise_text(question)
        short = token_count(text) <= SHORT_MAX_TOKENS
        hit = self.closed.match(text, lang)
        if hit is not None:
            return StaticAnswer(own_id(hit.intent), hit.title, hit.text, hit.lang, hit.reviewed_on, short,
                                "closed", 1.0, hit.held)
        top = self.handbook.index.search(text, limit=1)
        if not top or top[0].coverage <= self.coverage_min:
            return None
        entry = self.handbook.by_id[top[0].id]
        swedish = lang == "sv" or not SWEDISH_MARKERS.isdisjoint(raw_tokens(text))
        evidence = top[0].matched >= 2 or top[0].in_title      # one shared word is a title match or it is a guess
        closed = short and evidence and not swedish and not is_action_request(text, lang)
        return StaticAnswer(own_id(entry.id), entry.title, entry.text_en, "en", entry.reviewed_on, closed,
                            "handbook", top[0].coverage)
