"""Closed answers: who pays, what it costs, which model runs it, whether a key is needed (knowledge spec 3.3, F10 = a).

Nothing outside ``data/closed_answers.json`` ever states Phiuto's cost, provider or key, and the chat model is never
given them (data minimisation is the control). :meth:`ClosedSet.match` is deterministic: no model, no network. Each
trigger stem carries a language tag, and the reply language of a static answer is the tag of the stem that matched;
the request's ``lang`` hint only breaks an ``any`` tie. A closed intent may carry a native-reviewed ``text_sv``; when
the reply language is Swedish and there is none, the English sentence is served and the answer says it is English.

An intent whose ``status`` is ``draft`` (the founder has not approved the wording, D-K1; ``data_sent`` also waits for
the ledger sweep test, the published notice and OpenAI's retention status) is still matched, so the question never
reaches the model, but it is answered with the intent's ``holding_en`` sentence instead of the draft wording.

This module also owns :func:`is_action_request`: the closed word list that sends "show me ..." to the model.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..hosting import Hosting
from . import hygiene
from .handbook import ID_MAX, TEXT_MAX, KnowledgeDataError, check_date, check_keys, check_text, placeholder_values
from .retrieval import raw_tokens

CLOSED_PATH = Path(__file__).resolve().parent.parent / "data" / "closed_answers.json"
SHORT_MAX_TOKENS = 25            # [S] knowledge spec section 2
ACTION_WINDOW = 5                # [S] knowledge spec section 2: the FIRST five raw tokens
QUESTION_MAX_CHARS = 4_000       # [S] twice the backend's 2,000-character cap; a longer question is never matched, never closed
MIN_PREFIX = 4                   # a stem's last word may be a prefix only from this length ("ai" must not meet "air")
Lang = Literal["en", "sv"]
_TAGS = ("en", "sv", "any")

# The first ACTION_WINDOW raw tokens, before the stop list. Bare "where", "var", "do" and "go" are not here:
# "Where is my data kept?" and "Var lagras min data?" are handbook questions, and "var" is Swedish for "was".
ACTION_WORDS = frozenset({
    "show", "highlight", "point", "filter", "open", "switch", "set", "fill", "press", "click", "select", "reset",
    "scroll",
    "visa", "markera", "filtrera", "oppna", "byt", "fyll", "tryck", "klicka", "valj", "aterstall",
})
ACTION_PHRASES = (("take", "me"), ("do", "it"), ("go", "to"), ("ta", "mig"))


def is_action_request(question: str, lang: str = "") -> bool:
    """Does ``question`` ask Phiuto to show or do something on the page? Such a question goes to the model, which can
    propose a guide or an act intent; a handbook paragraph would explain without a ring. The test is a closed list on
    the FIRST five raw tokens of ``hygiene.normalise_text`` output, folded. ``lang`` is accepted for the caller's
    symmetry and does not narrow the list: a Swedish verb under an English hint must still count. The error is
    bounded either way: a false positive costs one model turn, a false negative serves an explanation."""
    head = raw_tokens(hygiene.normalise_text(question))[:ACTION_WINDOW]
    if any(word in ACTION_WORDS for word in head):
        return True
    return any(tuple(head[i:i + 2]) in ACTION_PHRASES for i in range(len(head) - 1))


def token_count(question: str) -> int:
    """The length rule's unit: the raw words of the normalised question, stop words and all."""
    return len(raw_tokens(hygiene.normalise_text(question)))


@dataclass(frozen=True)
class Stem:
    words: tuple[str, ...]      # folded; every word exact except the last, which may be a prefix of MIN_PREFIX+ letters
    lang: str                   # "en", "sv" or "any"
    max_words: int = 0          # 0: any length (up to the 25-token rule); else the question may not be longer


@dataclass(frozen=True)
class ClosedAnswer:
    intent: str
    title: str
    text: str                   # rendered; the holding sentence while the intent is a draft
    lang: Lang                  # the language the TEXT is in (a Swedish question served in English says "en")
    held: bool                  # True when ``text`` is the holding sentence
    reviewed_on: str


@dataclass(frozen=True)
class Intent:
    id: str
    title: str
    reviewed_on: str
    status: str
    stems: tuple[Stem, ...]
    text_en: str
    text_sv: str
    holding_en: str


def _occurs(window: Sequence[str], stem_words: tuple[str, ...]) -> bool:
    last = stem_words[-1]
    return list(window[:-1]) == list(stem_words[:-1]) and (
        window[-1] == last or (len(last) >= MIN_PREFIX and window[-1].startswith(last)))


class ClosedSet:
    def __init__(self, intents: tuple[Intent, ...], *, serve_drafts: bool) -> None:
        self.intents = intents
        self.serve_drafts = serve_drafts

    def match(self, question: str, lang: str = "") -> ClosedAnswer | None:
        """The intent whose longest trigger stem occurs in ``question`` (a tie goes to the file's order), or None."""
        if not isinstance(question, str) or len(question) > QUESTION_MAX_CHARS:
            return None
        words = raw_tokens(hygiene.normalise_text(question))
        best: tuple[int, Intent, Stem] | None = None
        for intent in self.intents:
            for stem in intent.stems:
                n = len(stem.words)
                if n > len(words) or (best is not None and n <= best[0]):
                    continue
                if stem.max_words and len(words) > stem.max_words:
                    continue
                if any(_occurs(words[i:i + n], stem.words) for i in range(len(words) - n + 1)):
                    best = (n, intent, stem)
        return None if best is None else self._reply(best[1], best[2], lang)

    def _reply(self, intent: Intent, stem: Stem, lang: str) -> ClosedAnswer:
        """The answer for a matched ``intent``: the holding sentence while it is a draft (unless drafts are previewed),
        else the Swedish text when the reply language is Swedish and one exists, else the English text. The reply
        language is the matched stem's tag; ``lang`` breaks only an ``any`` tie."""
        reply: Lang = ("sv" if lang == "sv" else "en") if stem.lang == "any" else stem.lang  # type: ignore[assignment]
        if intent.status != "approved" and not self.serve_drafts:
            return ClosedAnswer(intent.id, intent.title, intent.holding_en, "en", True, intent.reviewed_on)
        if reply == "sv" and intent.text_sv:
            return ClosedAnswer(intent.id, intent.title, intent.text_sv, "sv", False, intent.reviewed_on)
        return ClosedAnswer(intent.id, intent.title, intent.text_en, "en", False, intent.reviewed_on)

    def authored(self) -> frozenset[str]:
        """Every sentence this set may serve, for the output net's exact-match exemption (a closed sentence is never
        paraphrased or translated by a model, so a copy that differs by a character is not authored): the holding
        sentences always, and the wording of an intent that is approved (or previewed)."""
        out: set[str] = set()
        for intent in self.intents:
            out.add(intent.holding_en)
            if intent.status == "approved" or self.serve_drafts:
                out.update(t for t in (intent.text_en, intent.text_sv) if t)
        return frozenset(out)


def match(question: str, lang: str, answers: ClosedSet) -> ClosedAnswer | None:
    """``closed.match(question, lang)`` of the spec; the loaded set is explicit because the rendered text depends on
    the running configuration."""
    return answers.match(question, lang)


_INTENT_ID = re.compile(r"[a-z][a-z0-9_]*")        # underscores only: never collides with a handbook id (hyphens only)
_INTENT_KEYS = frozenset({"id", "title", "status", "reviewed_on", "stems", "text_en", "text_sv", "holding_en"})
_STEM_KEYS = frozenset({"text", "lang", "max_words"})
_OWNER = "closed_answers.json"


def _stem(who: str, raw: object) -> Stem:
    if not isinstance(raw, dict) or set(raw) - _STEM_KEYS or raw.get("lang") not in _TAGS or not isinstance(raw.get("text"), str):
        raise KnowledgeDataError("bad_stem", _OWNER, who, "a stem is {text, lang, max_words?} with lang en, sv or any")
    words = tuple(raw_tokens(raw["text"]))
    limit = raw.get("max_words", 0)
    if not words or isinstance(limit, bool) or not isinstance(limit, int) or not 0 <= limit <= SHORT_MAX_TOKENS:
        raise KnowledgeDataError("bad_stem", _OWNER, who, f"a stem has words, and max_words is 0 to {SHORT_MAX_TOKENS}")
    return Stem(words, raw["lang"], limit)


def _intent(row: object, values: Mapping[str, str], seen: set[str]) -> Intent:
    iid = row.get("id") if isinstance(row, dict) else None
    if not isinstance(iid, str) or not _INTENT_ID.fullmatch(iid) or len(iid) > ID_MAX or iid == "scout" or iid in seen:
        raise KnowledgeDataError("bad_id", _OWNER, "intent", "bad, reserved or duplicate intent id")
    seen.add(iid)
    who = f"intent {iid!r}"
    check_keys(_OWNER, who, row, _INTENT_KEYS)
    stems_raw = row.get("stems")
    if row.get("status") not in ("approved", "draft") or not isinstance(stems_raw, list) or not stems_raw:
        raise KnowledgeDataError("bad_status", _OWNER, who, "status is approved or draft, and stems is a non-empty list")
    return Intent(iid, check_text(_OWNER, f"{who} title", row.get("title"), values, limit=80),
                  check_date(_OWNER, f"{who} reviewed_on", row.get("reviewed_on")), row["status"],
                  tuple(_stem(who, s) for s in stems_raw),
                  check_text(_OWNER, f"{who} text_en", row.get("text_en"), values, limit=TEXT_MAX),
                  check_text(_OWNER, f"{who} text_sv", row.get("text_sv", ""), values, limit=TEXT_MAX, required=False),
                  check_text(_OWNER, f"{who} holding_en", row.get("holding_en"), values, limit=200))


def parse(raw: object, values: Mapping[str, str], *, serve_drafts: bool = False) -> ClosedSet:
    if not isinstance(raw, dict) or raw.get("version") != 1 or not isinstance(raw.get("intents"), list):
        raise KnowledgeDataError("bad_shape", _OWNER, "file", "expected {version: 1, intents: [...]}")
    seen: set[str] = set()
    return ClosedSet(tuple(_intent(row, values, seen) for row in raw["intents"]), serve_drafts=serve_drafts)


def load(hosting: Hosting, *, chat_buffer_minutes: int, path: Path = CLOSED_PATH,
         serve_drafts: bool = False) -> ClosedSet:
    """Read and render ``closed_answers.json`` against the running ``hosting``, through the same renderer and the
    same placeholder values as :func:`phiuto.knowledge.handbook.load`."""
    values = placeholder_values(hosting, chat_buffer_minutes)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise KnowledgeDataError("bad_shape", _OWNER, "file", "cannot be read as JSON") from None
    return parse(raw, values, serve_drafts=serve_drafts)
